package app.coincock.mobile

import android.app.Activity
import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.AtomicFile
import app.tauri.annotation.Command
import app.tauri.annotation.InvokeArg
import app.tauri.annotation.TauriPlugin
import app.tauri.plugin.Invoke
import app.tauri.plugin.JSObject
import app.tauri.plugin.Plugin
import java.io.File
import java.io.FileNotFoundException
import java.security.KeyStore
import java.security.MessageDigest
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

@InvokeArg
internal class CredentialArgs {
    lateinit var origin: String
    var token: String? = null
}

@TauriPlugin
class CredentialPlugin(activity: Activity) : Plugin(activity) {
    private val context = activity.applicationContext
    private val credentials = AndroidCredentialStore(context)

    @Command
    fun read(invoke: Invoke) = complete(invoke) { args ->
        JSObject().put("token", credentials.read(args.origin))
    }

    @Command
    fun save(invoke: Invoke) = complete(invoke) { args ->
        AlertMonitorService.stop(context)
        credentials.save(args.origin, requireNotNull(args.token))
        null
    }

    @Command
    fun delete(invoke: Invoke) = complete(invoke) { args ->
        AlertMonitorService.stop(context)
        credentials.delete(args.origin)
        null
    }

    private fun complete(invoke: Invoke, operation: (CredentialArgs) -> JSObject?) {
        try {
            val result = operation(invoke.parseArgs(CredentialArgs::class.java))
            if (result == null) invoke.resolve() else invoke.resolve(result)
        } catch (_: Exception) {
            invoke.reject("BACKEND_CREDENTIAL_UNAVAILABLE")
        }
    }
}

internal class AndroidCredentialStore(private val context: Context) {
    fun read(origin: String): String? = synchronized(credentialLock) {
        val file = credentialFile(origin)
        val bytes = try {
            file.readFully()
        } catch (error: FileNotFoundException) {
            if (file.baseFile.exists()) throw error
            return@synchronized null
        }

        require(bytes.size >= IV_SIZE + TAG_BITS / 8)
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.DECRYPT_MODE, checkNotNull(keyStore().getKey(KEY_ALIAS, null)),
            GCMParameterSpec(TAG_BITS, bytes, 0, IV_SIZE))
        cipher.updateAAD(origin.toByteArray(Charsets.UTF_8))
        val token = cipher.doFinal(bytes, IV_SIZE, bytes.size - IV_SIZE)
        token.toString(Charsets.UTF_8)
    }

    fun save(origin: String, token: String) = synchronized(credentialLock) {
        val file = credentialFile(origin)
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, encryptionKey())
        cipher.updateAAD(origin.toByteArray(Charsets.UTF_8))
        check(cipher.iv.size == IV_SIZE)
        val bytes = cipher.iv + cipher.doFinal(token.toByteArray(Charsets.UTF_8))
        val output = file.startWrite()
        try {
            output.write(bytes)
            file.finishWrite(output)
        } catch (error: Exception) {
            file.failWrite(output)
            throw error
        }
        check(file.readFully().contentEquals(bytes))
    }

    fun delete(origin: String) = synchronized(credentialLock) {
        val file = credentialFile(origin)
        file.delete()
        check(!file.baseFile.exists())
    }

    private fun credentialFile(origin: String): AtomicFile {
        val originHash = MessageDigest.getInstance("SHA-256")
            .digest(origin.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it) }
        return AtomicFile(File(context.noBackupFilesDir, "credential-$originHash"))
    }

    private fun keyStore(): KeyStore = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }

    private fun encryptionKey(): SecretKey {
        val existing = keyStore().getKey(KEY_ALIAS, null)
        if (existing != null) return existing as SecretKey
        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply {
            init(
                KeyGenParameterSpec.Builder(KEY_ALIAS,
                    KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .setRandomizedEncryptionRequired(true)
                    .setKeySize(256)
                    .build()
            )
        }.generateKey()
    }

    private companion object {
        const val KEY_ALIAS = "app.coincock.mobile.backend-credential"
        const val TRANSFORMATION = "AES/GCM/NoPadding"
        const val IV_SIZE = 12
        const val TAG_BITS = 128
        val credentialLock = Any()
    }
}
