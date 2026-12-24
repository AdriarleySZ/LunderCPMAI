package one.lunder.app.cpm

import android.accessibilityservice.AccessibilityService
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

    private val principal = Handler(Looper.getMainLooper())
    private var botao: Button? = null
    @Volatile private var ultimoPacoteDeJanela: String = ""

    override fun onServiceConnected() { instancia = this }
    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        // Jogos com SurfaceView podem não expor rootInActiveWindow.
        // O evento de mudança de janela continua identificando o app em foco.
        val pacote = event?.packageName?.toString().orEmpty()
        if (pacote.isNotBlank()) ultimoPacoteDeJanela = pacote
    }
    override fun onInterrupt() { PonteCpm.parar() }
    override fun onDestroy() {
        PonteCpm.parar()
        instancia = null
        super.onDestroy()
    }

    fun pacoteNaFrente(): String {
        // Prioriza a janela ativa do tipo APPLICATION. A janela flutuante de
        // acessibilidade do próprio LunderCode não pode mascarar o jogo.
        try {
            val janelaAplicativoAtiva = windows.firstOrNull {
                it.isActive && it.type == AccessibilityWindowInfo.TYPE_APPLICATION
            }
            janelaAplicativoAtiva?.root?.packageName?.toString()
                ?.takeIf { it.isNotBlank() }?.let { return it }
        } catch (_: Exception) {
            // Alguns fabricantes restringem a enumeração de janelas.
        }

        // Alguns jogos com SurfaceView não fornecem uma raiz de janela ativa.
        // Só retorna o pacote se a raiz realmente o identificar.
        rootInActiveWindow?.packageName?.toString()
            ?.takeIf { it.isNotBlank() }?.let { return it }

        // Último recurso: evento mais recente, que também é atualizado quando
        // o usuário volta para a janela do LunderCode.
        return ultimoPacoteDeJanela
    }

    /** Botão flutuante: mostra que o controle está ativo e interrompe tudo. */
    fun mostrarBotao(visivel: Boolean) = principal.post {
        val wm = getSystemService(WindowManager::class.java)
        botao?.let { wm.removeView(it) }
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

    private fun areaDoBotao(): Rect? = botao?.let {
        val xy = IntArray(2)
        it.getLocationOnScreen(xy)
        Rect(xy[0], xy[1], xy[0] + it.width, xy[1] + it.height)
    }

    /** Coordenadas 0..1. Bloqueia até o Android concluir; não chamar na thread principal. */

    /** Pinça multitouch simultânea. Coordenadas normalizadas 0..1. */
    fun pinch(
        ax1: Double, ay1: Double, bx1: Double, by1: Double,
        ax2: Double, ay2: Double, bx2: Double, by2: Double,
        ms: Long
    ): Boolean {
        if (!PonteCpm.armado || pacoteNaFrente() != PonteCpm.PACOTE_CPM) return false
        if (listOf(ax1, ay1, bx1, by1, ax2, ay2, bx2, by2).any { it !in 0.0..1.0 }) return false
        val t = Point()
        @Suppress("DEPRECATION")
        getSystemService(WindowManager::class.java).defaultDisplay.getRealSize(t)
        fun px(v: Double, max: Int) = (v * (max - 1)).toFloat()
        val pontos = listOf(
            floatArrayOf(px(ax1,t.x),px(ay1,t.y),px(bx1,t.x),px(by1,t.y)),
            floatArrayOf(px(ax2,t.x),px(ay2,t.y),px(bx2,t.x),px(by2,t.y))
        )
        val area = areaDoBotao()
        if (area != null && pontos.any { area.contains(it[0].toInt(),it[1].toInt()) || area.contains(it[2].toInt(),it[3].toInt()) }) return false
        val builder = GestureDescription.Builder()
        for (p in pontos) {
            val caminho = Path().apply { moveTo(p[0],p[1]); lineTo(p[2],p[3]) }
            builder.addStroke(GestureDescription.StrokeDescription(caminho, 0, ms))
        }
        val gesto = builder.build()
        val fim = CountDownLatch(1)
        var ok = false
        principal.post {
            val aceito = PonteCpm.armado && dispatchGesture(gesto, object : GestureResultCallback() {
                override fun onCompleted(d: GestureDescription?) { ok = true; fim.countDown() }
                override fun onCancelled(d: GestureDescription?) { fim.countDown() }
            }, null)
            if (!aceito) fim.countDown()
        }
        return fim.await(ms + 2000, TimeUnit.MILLISECONDS) && ok
    }

    fun gesto(x1: Double, y1: Double, x2: Double, y2: Double, ms: Long): Boolean {
        if (!PonteCpm.armado || pacoteNaFrente() != PonteCpm.PACOTE_CPM) return false
        val t = Point()
        @Suppress("DEPRECATION")
        getSystemService(WindowManager::class.java).defaultDisplay.getRealSize(t)
        fun px(v: Double, max: Int) = (v * (max - 1)).toFloat()
        val ax = px(x1, t.x); val ay = px(y1, t.y); val bx = px(x2, t.x); val by = px(y2, t.y)
        val area = areaDoBotao()
        if (area != null && (area.contains(ax.toInt(), ay.toInt()) || area.contains(bx.toInt(), by.toInt()))) return false
        val caminho = Path().apply { moveTo(ax, ay); if (ax != bx || ay != by) lineTo(bx, by) }
        val g = GestureDescription.Builder()
            .addStroke(GestureDescription.StrokeDescription(caminho, 0, ms)).build()
        val fim = CountDownLatch(1)
        var ok = false
        principal.post {
            val aceito = PonteCpm.armado && dispatchGesture(g, object : GestureResultCallback() {
                override fun onCompleted(d: GestureDescription?) { ok = true; fim.countDown() }
                override fun onCancelled(d: GestureDescription?) { fim.countDown() }
            }, null)
            if (!aceito) fim.countDown()
        }
        return fim.await(ms + 2000, TimeUnit.MILLISECONDS) && ok
    }
}
