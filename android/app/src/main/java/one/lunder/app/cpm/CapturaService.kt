package one.lunder.app.cpm

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.PixelFormat
import android.graphics.Point
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.Image
import android.media.ImageReader
import java.io.ByteArrayOutputStream
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import android.os.Looper
import android.view.WindowManager
import androidx.core.app.NotificationCompat

/** Captura em memória: guarda só uma miniatura 64x36 em tons de cinza, nada em disco. */
class CapturaService : Service() {
    companion object {
        @Volatile var ativo = false
        @Volatile var miniatura: ByteArray? = null
        private const val LADO_MAX = 1600
        private val trava = Any()
        private var ultimo: Bitmap? = null   // reaproveitado a cada quadro
        private var larguraUtil = 0

        /** JPEG colorido do último quadro, gerado só quando pedido. Fica em memória. */
        fun quadro(): ByteArray? {
          synchronized(trava) {
            val b = ultimo ?: return null
            val util = if (b.width == larguraUtil) b else Bitmap.createBitmap(b, 0, 0, larguraUtil, b.height)
            val saida = ByteArrayOutputStream()
            util.compress(Bitmap.CompressFormat.JPEG, 92, saida)
            if (util !== b) util.recycle()
            return saida.toByteArray()
          }
        }

        private fun guardar(img: Image) = synchronized(trava) {
            val p = img.planes[0]
            val largura = p.rowStride / p.pixelStride   // inclui o preenchimento da linha
            var b = ultimo
            if (b == null || b.width != largura || b.height != img.height) {
                b?.recycle()
                b = Bitmap.createBitmap(largura, img.height, Bitmap.Config.ARGB_8888)
                ultimo = b
            }
            p.buffer.rewind()
            b.copyPixelsFromBuffer(p.buffer)
            larguraUtil = img.width
        }
    }

    private var projecao: MediaProjection? = null
    private var tela: VirtualDisplay? = null
    private var leitor: ImageReader? = null

    // Quadros são copiados fora da thread principal para não travar a interface.
    private val fio = HandlerThread("cpm-captura").apply { start() }
    private val fundo by lazy { Handler(fio.looper) }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val canal = "cpm_captura"
        if (Build.VERSION.SDK_INT >= 26) getSystemService(NotificationManager::class.java)
            .createNotificationChannel(NotificationChannel(canal, "CPM AI", NotificationManager.IMPORTANCE_LOW))
        val n: Notification = NotificationCompat.Builder(this, canal)
            .setContentTitle("CPM AI está vendo a tela")
            .setSmallIcon(android.R.drawable.ic_menu_view).setOngoing(true).build()
        if (Build.VERSION.SDK_INT >= 29) startForeground(2, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
        else startForeground(2, n)

        @Suppress("DEPRECATION")
        val dados = intent?.getParcelableExtra<Intent>("dados")
        if (dados == null) { stopSelf(); return START_NOT_STICKY }
        if (projecao != null) return START_NOT_STICKY
        val p = getSystemService(MediaProjectionManager::class.java)
            .getMediaProjection(intent.getIntExtra("codigo", 0), dados)
        if (p == null) { stopSelf(); return START_NOT_STICKY }
        p.registerCallback(object : MediaProjection.Callback() {
            override fun onStop() { PonteCpm.parar(); stopSelf() }
        }, Handler(Looper.getMainLooper()))
        projecao = p
        val (w, h) = tamanho()
        val r = novoLeitor(w, h)
        tela = p.createVirtualDisplay("cpm", w, h, resources.displayMetrics.densityDpi,
            DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, r.surface, null, null)
        ativo = true
        return START_NOT_STICKY
    }

    private fun tamanho(): Pair<Int, Int> {
        val t = Point()
        @Suppress("DEPRECATION")
        getSystemService(WindowManager::class.java).defaultDisplay.getRealSize(t)
        val escala = minOf(1f, LADO_MAX.toFloat() / maxOf(t.x, t.y))
        return (t.x * escala).toInt() to (t.y * escala).toInt()
    }

    private fun novoLeitor(w: Int, h: Int): ImageReader {
        val r = ImageReader.newInstance(w, h, PixelFormat.RGBA_8888, 2)
        r.setOnImageAvailableListener({ fonte ->
            val img = fonte.acquireLatestImage() ?: return@setOnImageAvailableListener
            img.use {
                val plano = it.planes[0]
                val buf = plano.buffer
                val saida = ByteArray(64 * 36)
                for (y in 0 until 36) for (x in 0 until 64) {
                    val i = (y * it.height / 36) * plano.rowStride + (x * it.width / 64) * plano.pixelStride
                    val soma = (buf.get(i).toInt() and 255) + (buf.get(i + 1).toInt() and 255) + (buf.get(i + 2).toInt() and 255)
                    saida[y * 64 + x] = (soma / 3).toByte()
                }
                miniatura = saida
                guardar(it)
            }
        }, fundo)
        leitor = r
        return r
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        val t = tela ?: return
        val (w, h) = tamanho()
        val antigo = leitor
        t.resize(w, h, resources.displayMetrics.densityDpi)
        t.surface = novoLeitor(w, h).surface
        fundo.post { antigo?.close() }   // na mesma thread que lê
    }

    override fun onDestroy() {
        ativo = false
        miniatura = null
        tela?.release(); projecao?.stop()
        fundo.post {   // depois do último quadro em processamento
            leitor?.close()
            miniatura = null
            synchronized(trava) { ultimo?.recycle(); ultimo = null }
        }
        fio.quitSafely()
        super.onDestroy()
    }
}
