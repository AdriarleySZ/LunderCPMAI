"""Cliente do Tripo (gera modelos 3D a partir de texto ou imagem). Só biblioteca padrão.

API v2: https://api.tripo3d.ai/v2/openapi  (autenticação: Authorization: Bearer tsk_...)
O endereço fica na config (tripo_url) para o caso de a Tripo mudar de versão.
"""

import json
import mimetypes
import re
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

PRONTO = {"success"}
FALHOU = {"failed", "cancelled", "banned", "expired", "unknown"}


class ErroTripo(Exception):
    pass


# movimentos prontos da Tripo (a página oficial cita 100+; estes são os que ela lista por nome)
ANIMACOES = ("idle", "walk", "run", "dive", "climb", "jump", "slash", "shoot", "hurt", "fall", "turn")
TIPOS_RIG = ("biped", "quadruped", "hexapod", "octopod", "avian", "serpentine", "aquatic")
_RX_ENTRADA = re.compile(r"^(task_[\w-]{3,80}|https://[^\s]{8,1500})$")


class Tripo:
    def __init__(self, chave_fn, url_fn=lambda: "https://api.tripo3d.ai/v2/openapi",
                 url3_fn=lambda: "https://openapi.tripo3d.com/v3", modelo3_fn=lambda: "v3.1-20260211"):
        self._chave, self._url, self._url3, self._modelo3 = chave_fn, url_fn, url3_fn, modelo3_fn

    # ---------- baixo nível ----------
    def _base(self) -> str:
        return (self._url() or "https://api.tripo3d.ai/v2/openapi").rstrip("/")

    def _pedido(self, metodo: str, caminho: str, dados=None, bruto: bytes | None = None, tipo: str = "application/json", timeout: float = 60, base: str | None = None):
        chave = (self._chave() or "").strip()
        if not chave:
            raise ErroTripo("Falta a chave da Tripo (Ajustes → Agente de jogos → Chave da Tripo).")
        corpo = bruto if bruto is not None else (json.dumps(dados).encode("utf-8") if dados is not None else None)
        req = urllib.request.Request((base or self._base()) + caminho, data=corpo, method=metodo,
                                     headers={"Authorization": f"Bearer {chave}", "Content-Type": tipo, "User-Agent": "LunderCode/1.3"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                resp = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            texto = e.read().decode("utf-8", "replace")[:300]
            if e.code in (401, 403):
                raise ErroTripo("A Tripo recusou a chave (confira se copiou inteira, começa com tsk_).") from None
            if e.code == 429:
                raise ErroTripo("Limite da Tripo atingido, tente de novo em instantes.") from None
            raise ErroTripo(f"Erro {e.code} da Tripo: {texto}") from None
        except (urllib.error.URLError, OSError, TimeoutError, ValueError) as e:
            raise ErroTripo(f"Não consegui falar com a Tripo ({e}).") from None
        if isinstance(resp, dict) and resp.get("code") not in (0, None):
            raise ErroTripo(f"A Tripo respondeu: {resp.get('message') or resp.get('suggestion') or resp.get('code')}")
        return resp.get("data", resp) if isinstance(resp, dict) else resp

    # ---------- operações ----------
    def saldo(self) -> dict:
        d = self._pedido("GET", "/user/balance")
        return {"saldo": d.get("balance"), "bloqueado": d.get("frozen")}

    def criar_texto(self, prompt: str, negativo: str = "", limite_faces: int = 0, textura: bool = True) -> str:
        corpo = {"type": "text_to_model", "prompt": prompt[:1000]}
        if negativo:
            corpo["negative_prompt"] = negativo[:500]
        if limite_faces:
            corpo["face_limit"] = int(limite_faces)
        if not textura:
            corpo["texture"] = False
        return str(self._pedido("POST", "/task", corpo)["task_id"])

    def enviar_imagem(self, caminho: Path) -> tuple[str, str]:
        """Sobe uma imagem e devolve (tipo, file_token)."""
        caminho = Path(caminho)
        ext = caminho.suffix.lower().lstrip(".")
        if ext == "jpeg":
            ext = "jpg"
        if ext not in ("png", "jpg", "webp"):
            raise ErroTripo("A imagem precisa ser png, jpg ou webp.")
        limite = "----lundercode" + uuid.uuid4().hex
        mime = mimetypes.guess_type(caminho.name)[0] or "application/octet-stream"
        corpo = (f'--{limite}\r\nContent-Disposition: form-data; name="file"; filename="{caminho.name}"\r\n'
                 f"Content-Type: {mime}\r\n\r\n").encode() + caminho.read_bytes() + f"\r\n--{limite}--\r\n".encode()
        d = self._pedido("POST", "/upload", bruto=corpo, tipo=f"multipart/form-data; boundary={limite}", timeout=120)
        token = d.get("image_token") or d.get("file_token")
        if not token:
            raise ErroTripo("A Tripo não devolveu o código da imagem enviada.")
        return ext, str(token)

    def criar_imagem(self, caminho: Path, limite_faces: int = 0) -> str:
        tipo, token = self.enviar_imagem(caminho)
        corpo = {"type": "image_to_model", "file": {"type": tipo, "file_token": token}}
        if limite_faces:
            corpo["face_limit"] = int(limite_faces)
        return str(self._pedido("POST", "/task", corpo)["task_id"])

    def estado(self, tarefa: str) -> dict:
        if not re.fullmatch(r"[\w-]{6,80}", tarefa or ""):
            raise ErroTripo("código de tarefa inválido")
        return self._pedido("GET", f"/task/{tarefa}")

    @staticmethod
    def link_modelo(d: dict) -> str:
        saida = d.get("output") or {}
        for k in ("pbr_model", "model", "base_model"):
            v = saida.get(k)
            if isinstance(v, dict):
                v = v.get("url")
            if isinstance(v, str) and v.startswith("https://"):
                return v
        return ""

    def esperar(self, tarefa: str, ao_andar=None, limite_s: float = 600, espera_s: float = 3.0, parar=lambda: False) -> dict:
        t0 = time.time()
        while True:
            if parar():
                raise ErroTripo("interrompido")
            d = self.estado(tarefa)
            st = str(d.get("status", "")).lower()
            if ao_andar:
                ao_andar(st, d.get("progress"))
            if st in PRONTO:
                return d
            if st in FALHOU:
                raise ErroTripo(f"A Tripo não conseguiu gerar o modelo (status: {st}).")
            if time.time() - t0 > limite_s:
                raise ErroTripo("A Tripo demorou demais; tente de novo.")
            time.sleep(espera_s)

    def baixar(self, link: str, destino: Path) -> Path:
        if not link.startswith("https://"):
            raise ErroTripo("link de download inválido")
        destino = Path(destino)
        destino.parent.mkdir(parents=True, exist_ok=True)
        try:
            with urllib.request.urlopen(urllib.request.Request(link, headers={"User-Agent": "LunderCode/1.3"}), timeout=180) as r:
                destino.write_bytes(r.read())
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            raise ErroTripo(f"Falha ao baixar o modelo ({e}).") from None
        return destino

    def gerar(self, prompt: str, destino: Path, ao_andar=None, parar=lambda: False, imagem: Path | None = None, limite_faces: int = 0) -> Path:
        return self.gerar_com_dados(prompt, destino, ao_andar, parar, imagem, limite_faces)[0]

    def gerar_com_dados(self, prompt: str, destino: Path, ao_andar=None, parar=lambda: False, imagem: Path | None = None, limite_faces: int = 0):
        """Gera o modelo e devolve (arquivo, link_da_tripo, id_da_tarefa); o link serve de entrada para rig e animação."""
        tarefa = self.criar_imagem(imagem, limite_faces) if imagem else self.criar_texto(prompt, limite_faces=limite_faces)
        d = self.esperar(tarefa, ao_andar, parar=parar)
        link = self.link_modelo(d)
        if not link:
            raise ErroTripo("A Tripo terminou, mas não mandou o arquivo do modelo.")
        return self.baixar(link, destino), link, tarefa

    # ---------- API nova (v3): rig e animação ----------
    def _v3(self) -> str:
        return (self._url3() or "https://openapi.tripo3d.com/v3").rstrip("/")

    @staticmethod
    def entrada_valida(entrada: str) -> str:
        entrada = (entrada or "").strip()
        if not _RX_ENTRADA.match(entrada):
            raise ErroTripo("A entrada precisa ser o código de uma tarefa da Tripo (task_...) ou um link https do modelo.")
        return entrada

    def rig_criar(self, entrada: str, tipo: str = "biped", spec: str = "tripo", formato: str = "fbx") -> str:
        """Auto Rig (25 créditos): põe esqueleto no modelo. Devolve o id da tarefa."""
        if tipo not in TIPOS_RIG:
            raise ErroTripo("tipo de rig inválido: use " + ", ".join(TIPOS_RIG))
        corpo = {"input": self.entrada_valida(entrada), "rig_type": tipo, "spec": spec if spec in ("tripo", "mixamo") else "tripo",
                 "out_format": formato if formato in ("glb", "fbx") else "fbx"}
        if tipo != "biped":
            corpo["model"] = "v2.5-20260210"   # a versão do rig para criaturas (a padrão só serve para bípedes)
        return str(self._pedido("POST", "/animations/rig", corpo, base=self._v3())["task_id"])

    def animar_criar(self, tarefa_rig: str, animacao: str, formato: str = "fbx", no_lugar: bool = True) -> str:
        """Aplica um movimento pronto (10 créditos) num modelo com rig. `tarefa_rig` é o id devolvido pelo rig."""
        if not re.fullmatch(r"task_[\w-]{3,80}", tarefa_rig or ""):
            raise ErroTripo("Para animar, use o código (task_...) da tarefa de rig.")
        nome = (animacao or "").strip().lower().removeprefix("preset:")
        if not re.fullmatch(r"[a-z0-9_]{2,40}", nome):
            raise ErroTripo("nome de animação inválido (ex.: idle, walk, run, jump, slash, hurt)")
        formato = formato if formato in ("glb", "fbx") else "fbx"
        corpo = {"input": tarefa_rig, "animation": "preset:" + nome, "out_format": formato, "animate_in_place": bool(no_lugar)}
        if formato == "glb":
            corpo["bake_animation"] = True
        return str(self._pedido("POST", "/animations/retarget", corpo, base=self._v3())["task_id"])

    def estado3(self, tarefa: str) -> dict:
        if not re.fullmatch(r"task_[\w-]{3,80}", tarefa or ""):
            raise ErroTripo("código de tarefa inválido")
        return self._pedido("GET", f"/tasks/{tarefa}", base=self._v3())

    @staticmethod
    def link3(d: dict) -> str:
        v = (d.get("output") or {}).get("model_url")
        return v if isinstance(v, str) and v.startswith("https://") else ""

    def esperar3(self, tarefa: str, ao_andar=None, limite_s: float = 900, espera_s: float = 3.0, parar=lambda: False) -> dict:
        t0 = time.time()
        while True:
            if parar():
                raise ErroTripo("interrompido")
            d = self.estado3(tarefa)
            st = str(d.get("status", "")).lower()
            if ao_andar:
                ao_andar(st, d.get("progress"))
            if st in PRONTO:
                return d
            if st in FALHOU:
                raise ErroTripo(f"A Tripo não conseguiu (status: {st}" + (f", {d.get('error_message')}" if d.get("error_message") else "") + ").")
            if time.time() - t0 > limite_s:
                raise ErroTripo("A Tripo demorou demais; tente de novo.")
            time.sleep(espera_s)

    def rigar(self, entrada: str, destino: Path, tipo="biped", spec="tripo", ao_andar=None, parar=lambda: False):
        """Devolve (arquivo_com_rig, id_da_tarefa_de_rig)."""
        tarefa = self.rig_criar(entrada, tipo, spec, destino.suffix.lstrip(".") or "fbx")
        d = self.esperar3(tarefa, ao_andar, parar=parar)
        link = self.link3(d)
        if not link:
            raise ErroTripo("A Tripo terminou o rig, mas não mandou o arquivo.")
        return self.baixar(link, destino), tarefa

    def animar(self, tarefa_rig: str, animacao: str, destino: Path, no_lugar=True, ao_andar=None, parar=lambda: False) -> Path:
        tarefa = self.animar_criar(tarefa_rig, animacao, destino.suffix.lstrip(".") or "fbx", no_lugar)
        d = self.esperar3(tarefa, ao_andar, parar=parar)
        link = self.link3(d)
        if not link:
            raise ErroTripo("A Tripo terminou a animação, mas não mandou o arquivo.")
        return self.baixar(link, destino)
