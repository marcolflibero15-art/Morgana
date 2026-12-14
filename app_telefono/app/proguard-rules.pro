# Il codice di Morgana resta com'è (nomi compresi): la pagina lo chiama per nome (MorganaApp), Android apre servizi,
# ricevitori e widget per nome, e le suonerie si cercano per nome. Si alleggeriscono solo le librerie.
-keep class it.morgana.app.** { *; }
-keepclassmembers class * { @android.webkit.JavascriptInterface <methods>; }
-keepattributes *Annotation*, Signature, InnerClasses, EnclosingMethod
# OkHttp: le parti facoltative che non usiamo
-dontwarn org.conscrypt.**
-dontwarn org.bouncycastle.**
-dontwarn org.openjsse.**
