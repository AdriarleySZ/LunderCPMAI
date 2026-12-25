package one.lunder.app.cpm

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.AccessibilityServiceInfo
import android.accessibilityservice.GestureDescription
import android.graphics.Color
import android.graphics.Path
import android.graphics.PixelFormat
import android.graphics.Point
import android.graphics.Rect
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.WindowManager
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityWindowInfo
import android.widget.Button
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

class GestosService : AccessibilityService() {
    companion object {
        @Volatile var instancia: GestosService? = null
    }

    private data class Janela(
        val ordem: Int,
        val pacote: String,
        val tipo: Int,
        val limites: Rect
    )

    private val principal = Handler(Looper.getMainLooper())
    private var botao: Button? = null
    @Volatile private var ultimoPacoteDeJanela: String = ""
    // pacote de cada janela, para quando o jogo não expõe a árvore (root nulo)
    private val pacotesPorJanela = ConcurrentHashMap<Int, String>()

    override fun onServiceConnected() {
        instancia = this
        serviceInfo = serviceInfo.apply {
            flags = flags or AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS
            eventTypes = eventTypes or AccessibilityEvent.TYPE_WINDOWS_CHANGED or
                AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED
        }
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        val pacote = event?.packageName?.toString().orEmpty()
        if (pacote.isNotBlank() && event != null && event.windowId >= 0 &&
            event.eventType == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) {
            pacotesPorJanela[event.windowId] = pacote
        }
        if (pacote.isNotBlank() && (event?.eventType == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED || pacote == PonteCpm.PACOTE_CPM)) ultimoPacoteDeJanela = pacote
    }

    override fun onInterrupt() { PonteCpm.parar() }

    override fun onDestroy() {
        PonteCpm.parar()
        instancia = null
        super.onDestroy()
    }

    private fun janelasVisiveis(): List<Janela> {
        return try {
            // AccessibilityService.windows vem ordenado do topo para o fundo (Z-order).
            windows.mapIndexedNotNull { ordem, w ->
                val limites = Rect()
                w.getBoundsInScreen(limites)
                if (limites.isEmpty) return@mapIndexedNotNull null
                val raiz = try { w.root?.packageName?.toString().orEmpty() } catch (_: Exception) { "" }
                val pacote = raiz.ifBlank { pacotesPorJanela[w.id].orEmpty() }
                Janela(ordem, pacote, w.type, limites)
            }
        } catch (_: Exception) {
            emptyList()
        }
    }

    /**
     * Barras e alças pequenas do sistema (ex.: a da janela flutuante e a do modo jogo da Motorola)
     * não tiram o CPM da frente. Os gestos continuam proibidos de atravessá-las.
     */
    private fun acessorioPequeno(janela: Janela, areaCpm: Long): Boolean =
        janela.pacote in setOf("android", "com.android.systemui", "com.motorola.gamemode") &&
            janela.limites.width().toLong() * janela.limites.height() * 100L <= areaCpm * 10L

    /**
     * Ignora apenas a janela pequena do próprio LunderCode que flutua sobre o CPM.
     * Uma janela própria que ocupe mais de 60% da área do jogo continua sendo
     * considerada a primeira aplicação e, portanto, bloqueia a execução.
     */
    private fun primeiraJanelaAplicacao(lista: List<Janela>, cpm: Janela): Janela? {
        val areaCpm = cpm.limites.width().toLong() * cpm.limites.height().toLong()
        if (areaCpm <= 0L) return null

        return lista.firstOrNull { janela ->
            if (janela.tipo != AccessibilityWindowInfo.TYPE_APPLICATION) {
                false
            } else {
                val areaPropria = janela.limites.width().toLong() *
                    janela.limites.height().toLong()
                val overlayPequenoDoLunderCode =
                    janela.pacote == packageName &&
                    janela.ordem != cpm.ordem &&
                    areaPropria * 100L <= areaCpm * 60L
                !overlayPequenoDoLunderCode && !acessorioPequeno(janela, areaCpm)
            }
        }
    }

    /**
     * A janela de aplicação do CPM precisa ser a primeira janela de aplicação.
     * O overlay de acessibilidade do próprio LunderCode pode ficar acima dela;
     * overlays de terceiros/identidade desconhecida que a cubram são rejeitados.
     */
    fun pacoteNaFrente(): String {
        val lista = janelasVisiveis()
        if (lista.isEmpty()) return ""
        val cpm = lista.firstOrNull {
            it.tipo == AccessibilityWindowInfo.TYPE_APPLICATION &&
                (it.pacote == PonteCpm.PACOTE_CPM ||
                    (it.pacote.isBlank() && ultimoPacoteDeJanela == PonteCpm.PACOTE_CPM))
        } ?: return ""

        val primeiraApp = primeiraJanelaAplicacao(lista, cpm) ?: return ""
        if (primeiraApp.ordem != cpm.ordem) return primeiraApp.pacote

        val pacotesSistema = setOf("android", "com.android.systemui")
        val sobreposicaoDeTerceiro = lista.any { w ->
            w.ordem < cpm.ordem &&
                w.tipo != AccessibilityWindowInfo.TYPE_APPLICATION &&
                Rect.intersects(w.limites, cpm.limites) &&
                w.pacote != packageName &&
                !acessorioPequeno(w, cpm.limites.width().toLong() * cpm.limites.height()) &&
                !(w.tipo == AccessibilityWindowInfo.TYPE_SYSTEM && w.pacote in pacotesSistema)
        }
        if (sobreposicaoDeTerceiro) return ""
        return PonteCpm.PACOTE_CPM
    }

    /** Texto para a tela do CPM AI: o que o serviço enxerga agora. */
    fun diagnostico(): String {
        val t = Point()
        @Suppress("DEPRECATION")
        getSystemService(WindowManager::class.java).defaultDisplay.getRealSize(t)
        val tela = (t.x.toLong() * t.y).coerceAtLeast(1L)
        val linhas = janelasVisiveis().map {
            val tipo = if (it.tipo == AccessibilityWindowInfo.TYPE_APPLICATION) "app" else "tipo ${it.tipo}"
            val area = it.limites.width().toLong() * it.limites.height() * 100 / tela
            "${it.ordem}. ${it.pacote.ifBlank { "desconhecido" }} ($tipo, $area% da tela)"
        }
        return (listOf("Resultado: ${pacoteNaFrente().ifBlank { "nada reconhecido" }}",
            "Esperado: ${PonteCpm.PACOTE_CPM}", "Último app: $ultimoPacoteDeJanela") + linhas).joinToString("\n")
    }

    private fun cruzaRetangulo(x1: Float, y1: Float, x2: Float, y2: Float, r: Rect): Boolean {
        // Liang-Barsky: verifica o segmento inteiro, não apenas seus extremos.
        val dx = x2 - x1
        val dy = y2 - y1
        var t0 = 0f
        var t1 = 1f
        val p = floatArrayOf(-dx, dx, -dy, dy)
        val q = floatArrayOf(x1 - r.left, r.right - x1, y1 - r.top, r.bottom - y1)
        for (i in 0..3) {
            if (p[i] == 0f) {
                if (q[i] < 0f) return false
            } else {
                val t = q[i] / p[i]
                if (p[i] < 0f) t0 = maxOf(t0, t) else t1 = minOf(t1, t)
                if (t0 > t1) return false
            }
        }
        return true
    }

    private fun caminhoBloqueado(pontos: List<FloatArray>): Boolean {
        val lista = janelasVisiveis()
        val cpm = lista.firstOrNull {
            it.tipo == AccessibilityWindowInfo.TYPE_APPLICATION &&
                (it.pacote == PonteCpm.PACOTE_CPM ||
                    (it.pacote.isBlank() && ultimoPacoteDeJanela == PonteCpm.PACOTE_CPM))
        } ?: return true

        // Nunca permita que o traço saia da janela do CPM.
        if (pontos.any { p ->
                !cpm.limites.contains(p[0].toInt(), p[1].toInt()) ||
                    !cpm.limites.contains(p[2].toInt(), p[3].toInt())
            }) return true

        // Só janelas acima do CPM podem interceptar o gesto. Inclui o botão
        // flutuante do LunderCode: sua presença é permitida, atravessá-lo não.
        val acima = lista.filter { it.ordem < cpm.ordem }
        return pontos.any { p ->
            acima.any { w -> cruzaRetangulo(p[0], p[1], p[2], p[3], w.limites) }
        }
    }

    /** Botão flutuante de parada. Sua presença não tira o CPM da condição de primeiro plano. */
    fun mostrarBotao(visivel: Boolean) = principal.post {
        val wm = getSystemService(WindowManager::class.java)
        botao?.let { try { wm.removeView(it) } catch (_: Exception) { } }
        botao = null
        if (!visivel) return@post
        val b = Button(this).apply {
            text = "■ PARAR CPM AI"
            setTextColor(Color.WHITE)
            setBackgroundColor(Color.parseColor("#6D28D9"))
            setOnClickListener { PonteCpm.parar() }
        }
        val p = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE, PixelFormat.TRANSLUCENT
        )
        p.gravity = Gravity.TOP or Gravity.CENTER_HORIZONTAL
        wm.addView(b, p)
        botao = b
    }

    /** Pinça multitouch simultânea. Coordenadas normalizadas 0..1. */
    fun pinch(
        ax1: Double, ay1: Double, bx1: Double, by1: Double,
        ax2: Double, ay2: Double, bx2: Double, by2: Double,
        ms: Long
    ): Boolean {
        if (!PonteCpm.armado || pacoteNaFrente() != PonteCpm.PACOTE_CPM) return false
        val valores = listOf(ax1, ay1, bx1, by1, ax2, ay2, bx2, by2)
        if (valores.any { !it.isFinite() || it !in 0.0..1.0 } || ms <= 0) return false
        val t = Point()
        @Suppress("DEPRECATION")
        getSystemService(WindowManager::class.java).defaultDisplay.getRealSize(t)
        fun px(v: Double, max: Int) = (v * (max - 1)).toFloat()
        val pontos = listOf(
            floatArrayOf(px(ax1,t.x),px(ay1,t.y),px(bx1,t.x),px(by1,t.y)),
            floatArrayOf(px(ax2,t.x),px(ay2,t.y),px(bx2,t.x),px(by2,t.y))
        )
        if (caminhoBloqueado(pontos)) return false
        val builder = GestureDescription.Builder()
        for (p in pontos) {
            val caminho = Path().apply { moveTo(p[0],p[1]); lineTo(p[2],p[3]) }
            builder.addStroke(GestureDescription.StrokeDescription(caminho, 0, ms))
        }
        return despachar(builder.build(), ms)
    }

    fun gesto(x1: Double, y1: Double, x2: Double, y2: Double, ms: Long): Boolean {
        if (!PonteCpm.armado || pacoteNaFrente() != PonteCpm.PACOTE_CPM) return false
        if (listOf(x1,y1,x2,y2).any { !it.isFinite() || it !in 0.0..1.0 } || ms <= 0) return false
        val t = Point()
        @Suppress("DEPRECATION")
        getSystemService(WindowManager::class.java).defaultDisplay.getRealSize(t)
        fun px(v: Double, max: Int) = (v * (max - 1)).toFloat()
        val ax = px(x1,t.x); val ay = px(y1,t.y); val bx = px(x2,t.x); val by = px(y2,t.y)
        if (caminhoBloqueado(listOf(floatArrayOf(ax, ay, bx, by)))) return false
        val caminho = Path().apply { moveTo(ax, ay); if (ax != bx || ay != by) lineTo(bx, by) }
        val g = GestureDescription.Builder()
            .addStroke(GestureDescription.StrokeDescription(caminho, 0, ms)).build()
        return despachar(g, ms)
    }

    private fun despachar(gesto: GestureDescription, ms: Long): Boolean {
        val fim = CountDownLatch(1)
        var ok = false
        principal.post {
            val aceito = PonteCpm.armado && pacoteNaFrente() == PonteCpm.PACOTE_CPM &&
                dispatchGesture(gesto, object : GestureResultCallback() {
                    override fun onCompleted(d: GestureDescription?) { ok = true; fim.countDown() }
                    override fun onCancelled(d: GestureDescription?) { fim.countDown() }
                }, null)
            if (!aceito) fim.countDown()
        }
        return fim.await(ms + 2000, TimeUnit.MILLISECONDS) && ok
    }
}
