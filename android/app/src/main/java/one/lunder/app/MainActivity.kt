package one.lunder.app

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.webkit.PermissionRequest
import android.webkit.JavascriptInterface
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat

class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView
    private lateinit var status: TextView
    private val handler = Handler(Looper.getMainLooper())
    private var carregou = false
    private var seletor: ValueCallback<Array<Uri>>? = null
    private var permissaoAudioPendente: PermissionRequest? = null

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        status = TextView(this).apply {
            text = "Iniciando o LunderCode One…"
            setTextColor(0xFFFFFFFF.toInt())
            textSize = 16f
            setPadding(48, 96, 48, 48)
        }
        webView = WebView(this).apply {
            setBackgroundColor(0xFF05072E.toInt())
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.mediaPlaybackRequiresUserGesture = false
            settings.allowFileAccess = false
            settings.mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            if (Build.VERSION.SDK_INT >= 26) settings.safeBrowsingEnabled = true
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest): Boolean {
                    val host = r.url.host ?: ""
                    if (host == "127.0.0.1" || host == "localhost") return false
                    if (r.isForMainFrame) {
                        try { startActivity(Intent(Intent.ACTION_VIEW, r.url)) } catch (_: Exception) { }
                    }
                    return true
                }
            }
            webChromeClient = object : WebChromeClient() {
                override fun onPermissionRequest(request: PermissionRequest) {
                    runOnUiThread {
                        val audioSolicitado = request.resources.contains(PermissionRequest.RESOURCE_AUDIO_CAPTURE)
                        if (!audioSolicitado) {
                            request.deny()
                            return@runOnUiThread
                        }
                        if (ContextCompat.checkSelfPermission(this@MainActivity, Manifest.permission.RECORD_AUDIO)
                            == PackageManager.PERMISSION_GRANTED) {
                            request.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE))
                        } else {
                            permissaoAudioPendente?.deny()
                            permissaoAudioPendente = request
                            ActivityCompat.requestPermissions(this@MainActivity,
                                arrayOf(Manifest.permission.RECORD_AUDIO), 2)
                        }
                    }
                }

                override fun onShowFileChooser(
                    w: WebView, cb: ValueCallback<Array<Uri>>, params: WebChromeClient.FileChooserParams
                ): Boolean {
                    seletor?.onReceiveValue(null)
                    seletor = cb
                    return try {
                        startActivityForResult(params.createIntent(), 1)
                        true
                    } catch (e: Exception) {
                        seletor = null
                        false
                    }
                }
            }
            visibility = android.view.View.GONE
        }
        webView.addJavascriptInterface(AndroidBridge(), "LunderAndroid")
        val raiz = android.widget.FrameLayout(this)
        raiz.addView(webView)
        raiz.addView(status)
        setContentView(raiz)

        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.POST_NOTIFICATIONS), 3)
        }
        ContextCompat.startForegroundService(this, Intent(this, ServidorService::class.java))
        esperarServidor()
    }

    private inner class AndroidBridge {
        @JavascriptInterface
        fun abrirTermux() {
            if (!webView.url.orEmpty().startsWith("http://127.0.0.1:") && !webView.url.orEmpty().startsWith("http://localhost:")) return
            runOnUiThread {
                val intent = packageManager.getLaunchIntentForPackage("com.termux")
                    ?: Intent(Intent.ACTION_VIEW, Uri.parse("https://f-droid.org/packages/com.termux/"))
                try { startActivity(intent) } catch (_: Exception) { }
            }
        }
    }

    private fun esperarServidor() {
        handler.post(object : Runnable {
            override fun run() {
                val erro = Estado.erro
                if (erro != null) {
                    status.text = "Não foi possível iniciar o servidor:\n\n$erro"
                    return
                }
                if (Estado.porta != 0 && !carregou) {
                    carregou = true
                    webView.loadUrl("http://127.0.0.1:${Estado.porta}/")
                    webView.visibility = android.view.View.VISIBLE
                    status.visibility = android.view.View.GONE
                    return
                }
                handler.postDelayed(this, 400)
            }
        })
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == 2) {
            val request = permissaoAudioPendente
            permissaoAudioPendente = null
            if (request != null) {
                if (grantResults.isNotEmpty() && grantResults[0] == PackageManager.PERMISSION_GRANTED) {
                    request.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE))
                } else {
                    request.deny()
                }
            }
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (requestCode == 1) {
            seletor?.onReceiveValue(
                if (resultCode == RESULT_OK) android.webkit.WebChromeClient.FileChooserParams.parseResult(resultCode, data) else null
            )
            seletor = null
        } else {
            @Suppress("DEPRECATION")
            super.onActivityResult(requestCode, resultCode, data)
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (carregou && webView.canGoBack()) {
            webView.goBack()
        } else {
            @Suppress("DEPRECATION")
            super.onBackPressed()
        }
    }

    override fun onDestroy() {
        handler.removeCallbacksAndMessages(null)
        permissaoAudioPendente?.deny()
        permissaoAudioPendente = null
        webView.destroy()
        super.onDestroy()
    }
}
