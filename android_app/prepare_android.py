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
import android.net.Uri
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "arroyobeers/external").setMethodCallHandler { call, result ->
            if (call.method != "openChatGPT") {
                result.notImplemented()
            } else {
                try {
                    startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://chatgpt.com/")))
                    result.success(null)
                } catch (e: Exception) {
                    result.error("NO_BROWSER", "Abre ChatGPT manualmente.", null)
                }
            }
        }
    }
}
""",encoding="utf-8")
