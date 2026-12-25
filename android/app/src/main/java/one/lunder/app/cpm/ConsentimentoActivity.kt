package one.lunder.app.cpm

import android.app.Activity
import android.content.Intent
import android.media.projection.MediaProjectionManager
import android.os.Bundle
import androidx.core.content.ContextCompat

/** Só pede a autorização do sistema para capturar a tela. */
class ConsentimentoActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (savedInstanceState == null) {
            val m = getSystemService(MediaProjectionManager::class.java)
            // Android 14+ deixa escolher "um único app" (o Car Parking) ou a tela inteira.
            // Os gestos continuam protegidos pela checagem de janelas, não pela captura.
            val pedido = m.createScreenCaptureIntent()
            startActivityForResult(pedido, 1)
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (resultCode == RESULT_OK && data != null) {
            ContextCompat.startForegroundService(this,
                Intent(this, CapturaService::class.java).putExtra("codigo", resultCode).putExtra("dados", data))
        }
        finish()
    }
}
