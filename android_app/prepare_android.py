"""Generate Android scaffold without changing the app source, then add Internet permission."""
import pathlib, subprocess, xml.etree.ElementTree as ET
root=pathlib.Path(__file__).resolve().parent
subprocess.run(["flutter","create","--platforms=android","--project-name=ciclismo_ia","--org=org.ciclismoia","--no-pub","."],cwd=root,check=True)
ns="http://schemas.android.com/apk/res/android"
ET.register_namespace("android",ns)
tools_ns="http://schemas.android.com/tools"
ET.register_namespace("tools",tools_ns)
def update(path,debug=False):
    tree=ET.parse(path); manifest=tree.getroot()
    if not any(x.get("{"+ns+"}name")=="android.permission.INTERNET" for x in manifest.findall("uses-permission")):
        manifest.insert(0,ET.Element("uses-permission",{"{"+ns+"}name":"android.permission.INTERNET"}))
    app=manifest.find("application")
    if debug:
        if app is None: app=ET.SubElement(manifest,"application")
        app.set("{"+ns+"}usesCleartextTraffic","true")
        app.set("{"+tools_ns+"}replace","android:usesCleartextTraffic")
    else:
        app.set("{"+ns+"}label","Arroyobeers-fit")
        app.set("{"+ns+"}usesCleartextTraffic","false")
    tree.write(path,encoding="utf-8",xml_declaration=True)
update(root/"android/app/src/main/AndroidManifest.xml")
update(root/"android/app/src/debug/AndroidManifest.xml",True)

# Open only the official ChatGPT page. No tokens, personal data or prompt in the URL.
activity=root/"android/app/src/main/kotlin/org/ciclismoia/ciclismo_ia/MainActivity.kt"
activity.write_text("""package org.ciclismoia.ciclismo_ia

import android.content.Intent
import android.app.Activity
import android.net.Uri
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private var saveResult: MethodChannel.Result? = null
    private var saveBytes: ByteArray? = null
    private val saveRequest = 4817

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "arroyobeers/external").setMethodCallHandler { call, result ->
            when (call.method) {
                "openChatGPT" -> {
                    try {
                        startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://chatgpt.com/")))
                        result.success(null)
                    } catch (e: Exception) {
                        result.error("NO_BROWSER", "Abre ChatGPT manualmente.", null)
                    }
                }
                "saveFit" -> {
                    val filename = call.argument<String>("name")
                    val bytes = call.argument<ByteArray>("bytes")
                    if (filename == null || !Regex("[0-9]{8}-[a-f0-9]{8}[.]fit").matches(filename) ||
                        bytes == null || bytes.size !in 14..1048576 || saveResult != null) {
                        result.error("INVALID_FIT", "No se puede guardar este archivo.", null)
                    } else {
                        saveResult = result
                        saveBytes = bytes
                        try {
                            val intent = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                                addCategory(Intent.CATEGORY_OPENABLE)
                                type = "application/octet-stream"
                                putExtra(Intent.EXTRA_TITLE, filename)
                            }
                            startActivityForResult(intent, saveRequest)
                        } catch (e: Exception) {
                            saveResult = null
                            saveBytes = null
                            result.error("SAVE_FAILED", "No se pudo abrir el selector de archivos.", null)
                        }
                    }
                }
                else -> result.notImplemented()
            }
        }
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != saveRequest) return
        val result = saveResult
        val bytes = saveBytes
        saveResult = null
        saveBytes = null
        if (result == null || bytes == null) return
        if (resultCode != Activity.RESULT_OK || data?.data == null) {
            result.success(false)
            return
        }
        try {
            val uri = data.data ?: throw IllegalStateException()
            val stream = contentResolver.openOutputStream(uri) ?: throw IllegalStateException()
            stream.use { it.write(bytes) }
            result.success(true)
        } catch (e: Exception) {
            result.error("SAVE_FAILED", "No se pudo escribir el FIT.", null)
        }
    }
}
""",encoding="utf-8")
