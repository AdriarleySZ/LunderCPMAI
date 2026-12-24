package one.lunder.app

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.io.File
import java.io.FileOutputStream

/** Mantém o servidor Python do LunderCode vivo em segundo plano. */
class ServidorService : Service() {

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        one.lunder.app.cpm.PonteCpm.contexto = applicationContext
        val canal = "lunder_servidor"
        val nm = getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            nm.createNotificationChannel(
                NotificationChannel(canal, "Servidor local", NotificationManager.IMPORTANCE_LOW)
            )
        }
        val abrir = android.app.PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java),
            android.app.PendingIntent.FLAG_IMMUTABLE
        )
        val notificacao: Notification = NotificationCompat.Builder(this, canal)
            .setContentTitle("LunderCode One")
            .setContentText("Servidor local em execução")
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentIntent(abrir)
            .setOngoing(true)
            .build()
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(1, notificacao, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(1, notificacao)
        }

        if (Estado.porta == 0 && !Estado.iniciando) {
            Estado.erro = null
            Estado.iniciando = true
            Thread {
                try {
                    val web = copiarWeb()
                    if (!Python.isStarted()) Python.start(AndroidPlatform(applicationContext))
                    val projetos = File(getExternalFilesDir(null) ?: filesDir, "LunderCode-Projetos")
                    val porta = Python.getInstance().getModule("android_main")
                        .callAttr("iniciar", filesDir.absolutePath, web.absolutePath, projetos.absolutePath, 8765)
                        .toInt()
                    Estado.porta = porta
                } catch (e: Throwable) {
                    Estado.erro = e.toString()
                } finally {
                    Estado.iniciando = false
                }
            }.start()
        }
        return START_STICKY
    }


    override fun onDestroy() {
        try {
            if (Python.isStarted()) Python.getInstance().getModule("android_main").callAttr("parar")
        } catch (_: Throwable) { }
        Estado.porta = 0
        Estado.iniciando = false
        super.onDestroy()
    }

    /** Copia a pasta web dos assets para o armazenamento interno (o servidor Python precisa de arquivos reais). */
    private fun copiarWeb(): File {
        val destino = File(filesDir, "web")
        val marca = File(filesDir, "web.versao")
        val versao = packageManager.getPackageInfo(packageName, 0).let {
            @Suppress("DEPRECATION") it.versionCode.toString() + "-" + it.lastUpdateTime
        }
        if (destino.isDirectory && marca.exists() && marca.readText() == versao) return destino
        destino.deleteRecursively()
        copiarPasta("web", destino)
        marca.writeText(versao)
        return destino
    }

    private fun copiarPasta(origem: String, destino: File) {
        val itens = assets.list(origem) ?: emptyArray()
        if (itens.isEmpty()) {
            destino.parentFile?.mkdirs()
            assets.open(origem).use { i -> FileOutputStream(destino).use { o -> i.copyTo(o) } }
        } else {
            destino.mkdirs()
            for (n in itens) copiarPasta("$origem/$n", File(destino, n))
        }
    }
}

object Estado {
    @Volatile var porta: Int = 0
    @Volatile var iniciando: Boolean = false
    @Volatile var erro: String? = null
}
