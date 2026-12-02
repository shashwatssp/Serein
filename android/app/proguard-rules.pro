# ExecuTorch / sherpa-onnx JNI entry points are called from Kotlin.
-keep class org.pytorch.executorch.** { *; }
-keep class com.k2fsa.sherpa.onnx.** { *; }
-dontwarn org.pytorch.**
