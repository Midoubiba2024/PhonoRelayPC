package com.exemple.agent

import android.util.Log

/** Journalisation minimale, préfixée et bornée. */
object Log {
    private const val TAG = "agent"

    fun i(msg: String) = android.util.Log.i(TAG, msg)
    fun w(msg: String, t: Throwable? = null) =
        if (t == null) android.util.Log.w(TAG, msg) else android.util.Log.w(TAG, msg, t)
    fun e(msg: String, t: Throwable? = null) =
        if (t == null) android.util.Log.e(TAG, msg) else android.util.Log.e(TAG, msg, t)
}
