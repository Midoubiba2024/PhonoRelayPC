package com.exemple.agent

import android.content.Context
import okio.ByteString.Companion.toByteString
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import java.io.File
import java.security.KeyStore
import java.security.SecureRandom
import java.security.cert.CertificateFactory
import java.util.concurrent.TimeUnit
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManagerFactory
import kotlin.random.Random

/**
 * Client WSS sortant, mutuelle authentification (mTLS).
 *
 * Sortant uniquement : aucun port ouvert côté téléphone. Reconnexion à back-off
 * exponentiel avec gigue. Les certificats vivent dans filesDir :
 *   client.p12  (keystore PKCS12, mot de passe « changeit »)
 *   ca.pem      (autorité qui a signé le serveur et les clients)
 */
class NetClient(
    private val ctx: Context,
    private val onMessage: (String) -> Unit,
    private val onState: (String) -> Unit
) {

    private var socket: WebSocket? = null
    private var attempts = 0
    @Volatile var connected = false
        private set

    private val client: OkHttpClient by lazy {
        val builder = OkHttpClient.Builder()
            .pingInterval(20, TimeUnit.SECONDS)
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(0, TimeUnit.MILLISECONDS)

        runCatching {
            // certificat client facultatif : en mode jeton, seul le serveur est vérifié
            val km = runCatching { keyManager().keyManagers }.getOrNull()
            val tm = trustManager()
            val ssl = SSLContext.getInstance("TLS")
            ssl.init(km, tm.trustManagers, SecureRandom())
            val x509 = tm.trustManagers.filterIsInstance<javax.net.ssl.X509TrustManager>().first()
            builder.sslSocketFactory(ssl.socketFactory, x509)
        }.onFailure { Log.w("mTLS indisponible, repli TLS simple", it) }

        builder.build()
    }

    private fun files() = File(ctx.filesDir, "tls")

    private fun keyManager(): KeyManagerFactory {
        val p12 = File(files(), "client.p12")
        require(p12.exists()) { "client.p12 manquant" }
        val ks = KeyStore.getInstance("PKCS12")
        p12.inputStream().use { ks.load(it, PWD.toCharArray()) }
        return KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm())
            .apply { init(ks, PWD.toCharArray()) }
    }

    private fun trustManager(): TrustManagerFactory {
        val pem = File(files(), "ca.pem")
        require(pem.exists()) { "ca.pem manquant" }
        val cf = CertificateFactory.getInstance("X.509")
        val ks = KeyStore.getInstance(KeyStore.getDefaultType()).apply { load(null, null) }
        pem.inputStream().use { input ->
            cf.generateCertificates(input).forEachIndexed { i, cert ->
                ks.setCertificateEntry("ca$i", cert)
            }
        }
        return TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm())
            .apply { init(ks) }
    }

    fun connect(url: String) {
        onState(if (connected) "déjà connecté" else "connexion")
        val req = Request.Builder().url(url).build()
        socket = client.newWebSocket(req, object : WebSocketListener() {
            override fun onOpen(ws: WebSocket, response: Response) {
                connected = true
                attempts = 0
                Log.i("connecté")
                onState("connecté")
            }

            override fun onMessage(ws: WebSocket, text: String) {
                runCatching { onMessage(text) }
            }

            override fun onFailure(ws: WebSocket, t: Throwable, response: Response?) {
                connected = false
                Log.w("connexion perdue", t)
                onState("perdu")
                reconnect(url)
            }

            override fun onClosed(ws: WebSocket, code: Int, reason: String) {
                connected = false
                onState("fermé $code")
                reconnect(url)
            }
        })
    }

    private fun reconnect(url: String) {
        attempts++
        val base = minOf(60_000L, 1_000L shl minOf(attempts, 6))
        val delay = base + Random.nextLong(0, base / 2 + 1)
        Log.i("reconnexion dans ${delay}ms")
        android.os.Handler(ctx.mainLooper).postDelayed({
            if (!connected) connect(url)
        }, delay)
    }

    fun send(text: String): Boolean = socket?.send(text) ?: false

    fun sendBinary(bytes: ByteArray): Boolean = socket?.send(bytes.toByteString()) ?: false

    fun close() {
        connected = false
        runCatching { socket?.close(1000, "arrêt") }
        socket = null
    }

    companion object {
        private const val PWD = "changeit"
    }
}
