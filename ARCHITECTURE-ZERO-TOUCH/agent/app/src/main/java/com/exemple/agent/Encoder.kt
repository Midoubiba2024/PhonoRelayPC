package com.exemple.agent

import android.media.MediaCodec
import android.media.MediaCodecInfo
import android.media.MediaFormat
import android.os.Bundle
import android.view.Surface
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Encodeur H.264 à surface d'entrée.
 *
 * La surface est fournie par MediaCodec et alimentée soit par un VirtualDisplay
 * (écran), soit par une session caméra : un seul tuyau pour les deux sources.
 * Les unités sont remises au réseau telles quelles, avec le drapeau « image clé ».
 */
class H264Encoder(
    private val width: Int,
    private val height: Int,
    private val bitrate: Int,
    private val fps: Int,
    private val sink: (ByteArray, Boolean) -> Unit
) {

    private var codec: MediaCodec? = null
    private var thread: Thread? = null
    private val running = AtomicBoolean(false)

    lateinit var inputSurface: Surface
        private set

    fun start() {
        val format = MediaFormat.createVideoFormat(MIME, width, height).apply {
            setInteger(
                MediaFormat.KEY_COLOR_FORMAT,
                MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface
            )
            setInteger(MediaFormat.KEY_BIT_RATE, bitrate)
            setInteger(MediaFormat.KEY_FRAME_RATE, fps)
            setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 1)
            setInteger(MediaFormat.KEY_BITRATE_MODE, MediaCodecInfo.EncoderCapabilities.BITRATE_MODE_VBR)
        }
        val c = MediaCodec.createEncoderByType(MIME)
        c.configure(format, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
        inputSurface = c.createInputSurface()
        c.start()
        codec = c
        running.set(true)
        thread = Thread({ drain(c) }, "h264").apply { isDaemon = true; start() }
    }

    private fun drain(c: MediaCodec) {
        val info = MediaCodec.BufferInfo()
        while (running.get()) {
            val index = try {
                c.dequeueOutputBuffer(info, 10_000)
            } catch (t: Throwable) {
                Log.e("drain", t); break
            }
            when {
                index == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED -> Log.i("format de sortie prêt")
                index >= 0 -> {
                    val buf = c.getOutputBuffer(index) ?: continue
                    if (info.size > 0) {
                        val data = ByteArray(info.size)
                        buf.position(info.offset)
                        buf.get(data)
                        val key = info.flags and MediaCodec.BUFFER_FLAG_KEY_FRAME != 0 ||
                            info.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG != 0
                        runCatching { sink(data, key) }
                    }
                    c.releaseOutputBuffer(index, false)
                    if (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0) break
                }
            }
        }
    }

    fun requestKeyFrame() {
        val c = codec ?: return
        runCatching {
            c.setParameters(Bundle().apply {
                putInt(MediaCodec.PARAMETER_KEY_REQUEST_SYNC_FRAME, 0)
            })
        }
    }

    fun stop() {
        running.set(false)
        thread?.join(1_000)
        runCatching { codec?.stop() }
        runCatching { codec?.release() }
        codec = null
    }

    companion object {
        private const val MIME = MediaFormat.MIMETYPE_VIDEO_AVC
    }
}
