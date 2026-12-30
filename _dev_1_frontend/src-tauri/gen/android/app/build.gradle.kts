import java.util.Properties
import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("rust")
}

abstract class GenerateSocialMonitorSounds : DefaultTask() {
    @get:InputFiles
    @get:PathSensitive(PathSensitivity.RELATIVE)
    abstract val sounds: ConfigurableFileCollection

    @get:OutputDirectory
    abstract val resources: DirectoryProperty

    @get:Inject
    abstract val files: FileSystemOperations

    @TaskAction
    fun generate() {
        files.sync {
            from(sounds) { into("raw") }
            into(resources)
        }
    }
}

val tauriProperties = Properties().apply {
    val propFile = file("tauri.properties")
    if (propFile.exists()) {
        propFile.inputStream().use { load(it) }
    }
}

android {
    compileSdk = 36
    namespace = "app.coincock.mobile"
    defaultConfig {
        manifestPlaceholders["usesCleartextTraffic"] = "false"
        applicationId = "app.coincock.mobile"
        minSdk = 29
        targetSdk = 36
        versionCode = tauriProperties.getProperty("tauri.android.versionCode", "1").toInt()
        versionName = tauriProperties.getProperty("tauri.android.versionName", "1.0")
    }
    mapOf("coincock" to "COINCOCK_ANDROID", "coincockDev" to "COINCOCK_ANDROID_DEV").forEach { (name, prefix) ->
        val signingFile = providers.environmentVariable("${prefix}_KEYSTORE").orNull
        if (signingFile != null) {
            signingConfigs.create(name) {
                storeFile = file(signingFile)
                keyAlias = providers.environmentVariable("${prefix}_KEY_ALIAS").get()
                storePassword = providers.environmentVariable("${prefix}_STORE_PASSWORD").get()
                keyPassword = providers.environmentVariable("${prefix}_KEY_PASSWORD").get()
            }
        }
    }
    buildTypes {
        getByName("debug") {
            signingConfig = signingConfigs.findByName("coincockDev")
            manifestPlaceholders["usesCleartextTraffic"] = "true"
            isDebuggable = true
            isJniDebuggable = true
            isMinifyEnabled = false
            packaging {
                jniLibs.keepDebugSymbols.add("*/arm64-v8a/*.so")
                jniLibs.keepDebugSymbols.add("*/armeabi-v7a/*.so")
                jniLibs.keepDebugSymbols.add("*/x86/*.so")
                jniLibs.keepDebugSymbols.add("*/x86_64/*.so")
            }
        }
        getByName("release") {
            signingConfig = signingConfigs.findByName("coincock")
            optimization {
               enable = true
            }
            proguardFiles(
                *fileTree(".") {
                  include("**/*.pro")
                  exclude("build/**")
                }.files.toTypedArray()
            )
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_1_8
        targetCompatibility = JavaVersion.VERSION_1_8
    }
    buildFeatures {
        buildConfig = true
    }
}

androidComponents {
    onVariants { variant ->
        val variantName = variant.name.replaceFirstChar { it.uppercaseChar() }
        val generateSounds = tasks.register<GenerateSocialMonitorSounds>("generate${variantName}SocialMonitorSounds") {
            sounds.from(fileTree("../../../../public") { include("tv_alert_*.mp3") })
        }
        variant.sources.res?.addGeneratedSourceDirectory(generateSounds, GenerateSocialMonitorSounds::resources)
    }
}

kotlin {
    compilerOptions {
        jvmTarget = JvmTarget.JVM_1_8
    }
}

rust {
    rootDirRel = "../../../"
}

dependencies {
    implementation("androidx.webkit:webkit:1.14.0")
    implementation("androidx.appcompat:appcompat:1.7.1")
    implementation("androidx.activity:activity-ktx:1.10.1")
    implementation("com.google.android.material:material:1.12.0")
    implementation("androidx.lifecycle:lifecycle-process:2.10.0")
    testImplementation("junit:junit:4.13.2")
    androidTestImplementation("androidx.test.ext:junit:1.1.4")
    androidTestImplementation("androidx.test.espresso:espresso-core:3.5.0")
}

apply(from = file("tauri.build.gradle.kts"))
