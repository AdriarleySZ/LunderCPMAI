package one.lunder.app.cpm

import android.content.Context
import android.content.Intent
import android.graphics.BitmapFactory
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit
import android.provider.Settings

/** Único ponto que o Python chama. */
object PonteCpm {
    const val PACOTE_CPM = "com.olzhas.carparking.multyplayer"
    @Volatile var contexto: Context? = null
    @Volatile var armado = false
    @Volatile var parada = false

    @JvmStatic fun acessibilidadeAtiva() = GestosService.instancia != null
    @JvmStatic fun capturaAtiva() = CapturaService.ativo
    @JvmStatic fun cpmNaFrente() = GestosService.instancia?.pacoteNaFrente() == PACOTE_CPM
    @JvmStatic fun diagnostico(): String =
        GestosService.instancia?.diagnostico() ?: "Acessibilidade desativada."
    @JvmStatic fun paradaPedida() = parada
    @JvmStatic fun miniatura(): ByteArray? = CapturaService.miniatura

    @JvmStatic fun quadro(): ByteArray? = CapturaService.quadro()

    /** OCR local (ML Kit). JSON com texto e caixa 0..1. Não chamar na thread principal. */
    @JvmStatic fun ocr(jpg: ByteArray): String {
        val bmp = BitmapFactory.decodeByteArray(jpg, 0, jpg.size) ?: return "[]"
        val leitor = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
        try {
            val r = Tasks.await(leitor.process(InputImage.fromBitmap(bmp, 0)), 10, TimeUnit.SECONDS)
            val lista = JSONArray()
            for (bloco in r.textBlocks) for (linha in bloco.lines) {
                val c = linha.boundingBox ?: continue
                lista.put(JSONObject().put("texto", linha.text).put("caixa", JSONArray()
                    .put(c.left.toDouble() / bmp.width).put(c.top.toDouble() / bmp.height)
                    .put(c.right.toDouble() / bmp.width).put(c.bottom.toDouble() / bmp.height)))
            }
            return lista.toString()
        } finally {
            leitor.close()
            bmp.recycle()
        }
    }

    @JvmStatic fun armar(ligado: Boolean) {
        armado = ligado
        if (ligado) parada = false
        GestosService.instancia?.mostrarBotao(ligado)
    }

    @JvmStatic fun gesto(x1: Double, y1: Double, x2: Double, y2: Double, ms: Int): Boolean =
        GestosService.instancia?.gesto(x1, y1, x2, y2, ms.toLong()) ?: false

    @JvmStatic fun pinch(
        ax1: Double, ay1: Double, bx1: Double, by1: Double,
        ax2: Double, ay2: Double, bx2: Double, by2: Double, ms: Int
    ): Boolean = GestosService.instancia?.pinch(
        ax1, ay1, bx1, by1, ax2, ay2, bx2, by2, ms.toLong()
    ) ?: false

    fun parar() {
        parada = true
        armar(false)
    }

    @JvmStatic fun abrirAcessibilidade() = abrir(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
    @JvmStatic fun pedirCaptura() {
        contexto?.let { abrir(Intent(it, ConsentimentoActivity::class.java)) }
    }

    private fun abrir(i: Intent) {
        contexto?.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }
}
