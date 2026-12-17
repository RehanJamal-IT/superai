import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    namespace = "com.rehan.superai"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.rehan.superai"
        minSdk = 31
        targetSdk = 36
        versionCode = 20
        versionName = "2.0.0"
        ndk { abiFilters += listOf("arm64-v8a") }   // modern phones (Infinix GT 30 Pro = arm64)
    }

    // Own signing key kept in this folder (superai.keystore, made by build_apk.bat) so the app signature never
    // changes: updates install over the old app, and Google Drive sign-in keeps working (same SHA-1).
    signingConfigs {
        create("superai") {
            storeFile = rootProject.file("superai.keystore")
            storePassword = "superai123"
            keyAlias = "superai"
            keyPassword = "superai123"
        }
    }
    buildTypes {
        debug { signingConfig = signingConfigs.getByName("superai") }
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("superai")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures { compose = true }
    packaging { resources { excludes += setOf("META-INF/DEPENDENCIES", "META-INF/LICENSE*", "META-INF/NOTICE*") } }
}

kotlin {
    compilerOptions { jvmTarget.set(JvmTarget.JVM_17) }
}

dependencies {
    // Google's on-device LLM runtime (runs Gemma / Qwen models fully offline, GPU accelerated)
    implementation("com.google.ai.edge.litertlm:litertlm-android:0.17.1")

    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7")
    implementation(platform("androidx.compose:compose-bom:2024.12.01"))
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.material3:material3")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    implementation("org.jsoup:jsoup:1.18.1")   // read web pages for internet look-ups
    implementation("com.google.android.gms:play-services-auth:22.0.0")   // Google account permission for Drive backup
    implementation("com.tom-roush:pdfbox-android:2.0.27.0")          // read text from PDF files (offline)
    implementation("com.google.mlkit:text-recognition:16.0.1")       // read text in photos/screenshots (offline)
    implementation("androidx.work:work-runtime-ktx:2.9.1")                // background price alerts every 15 min
}
