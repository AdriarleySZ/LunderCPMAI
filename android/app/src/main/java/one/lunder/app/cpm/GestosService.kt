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
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

class GestosService : AccessibilityService() {
    companion object {
        @Volatile var instancia: GestosService? = null
    }

    private data class Janela(
        val pacote: String,
        val tipo: Int,
        val limites: Rect,
        val ativa: Boolean,
        val focada: Boolean
    )

    private val principal = Handler(Looper.getMainLooper())
    private var botao: Button? = null
    @Volatile private var ultimoPacoteDeJanela: String = ""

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
            windows.mapNotNull { w ->
                val limites = Rect()
                w.getBoundsInScreen(limites)
                if (limites.isEmpty) return@mapNotNull null
                val pacote = try { w.root?.packageName?.toString().orEmpty() } catch (_: Exception) { "" }
                Janela(pacote, w.type, limites, w.isActive, w.isFocused)
            }
        } catch (_: Exception) {
            emptyList()
        }
    }

    /**
     * Só considera o CPM em primeiro plano quando a janela de aplicação do jogo
     * está presente e nenhuma outra aplicação ocupa a camada de aplicação acima.
     * A janela flutuante do próprio LunderCode é permitida, mas não mascara outra app.
     */
    fun pacoteNaFrente(): String {
        val lista = janelasVisiveis()
        if (lista.isEmpty()) return ""
        val apps = lista.filter { it.tipo == AccessibilityWindowInfo.TYPE_APPLICATION }
        if (apps.isEmpty()) return ""
        val topoApp = apps.first()
        if (topoApp.pacote.isNotBlank() && topoApp.pacote != PonteCpm.PACOTE_CPM) return topoApp.pacote
        // Alguns jogos expõem uma janela sem nó raiz (SurfaceView). Nesse caso,
        // o evento de estado da janela confirma o pacote, mas a janela ainda precisa existir.
        if (topoApp.pacote.isBlank() && ultimoPacoteDeJanela != PonteCpm.PACOTE_CPM) return ""
        val cpm = apps.firstOrNull { it.pacote == PonteCpm.PACOTE_CPM } ?: topoApp
        if (cpm.pacote.isNotBlank() && cpm.pacote != PonteCpm.PACOTE_CPM) return ""

        val janelaCpm = cpm.limites
        val overlayEstranho = lista.any { w ->
            w.tipo != AccessibilityWindowInfo.TYPE_APPLICATION &&
                w.pacote.isNotBlank() &&
                w.pacote != packageName &&
                w.limites.width() > 0 && w.limites.height() > 0 &&
                Rect.intersects(w.limites, janelaCpm)
        }
        if (overlayEstranho) return ""
        return PonteCpm.PACOTE_CPM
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
            it.tipo == AccessibilityWindowInfo.TYPE_APPLICATION && it.pacote == PonteCpm.PACOTE_CPM
        } ?: return true
        // Qualquer janela que não seja a própria janela do jogo bloqueia o traço
        // quando o segmento cruza seus limites (inclui o botão flutuante do LunderCode).
        val outras = lista.filterNot {
            it.tipo == AccessibilityWindowInfo.TYPE_APPLICATION &&
                it.pacote == PonteCpm.PACOTE_CPM && it.limites == cpm.limites
        }
        return pontos.any { p ->
            outras.any { w -> cruzaRetangulo(p[0], p[1], p[2], p[3], w.limites) }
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
