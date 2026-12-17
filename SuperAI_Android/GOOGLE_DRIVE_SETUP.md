# Google Drive backup - one-time setup (about 10 minutes)

Google only lets an app use Google Drive after the app is registered with Google. You do this
once, with your own Gmail. It's free.

1. Run **build_apk.bat** once. It shows the **SHA1** and also saves it in `SHA1_for_Google.txt`.
2. Open https://console.cloud.google.com and sign in with **rehanjamal88@gmail.com**.
3. Click **Select a project → New project**. Name it `SuperAI`, then click **Create**.
4. Go to **APIs & Services → Library**, search for **Google Drive API** and click **Enable**.
5. Go to **Google Auth Platform** (the OAuth consent screen):
   - **Branding**: App name `SuperAI`, support email = your Gmail. Click **Save**.
   - **Audience**: choose **External**, then **Publish app**. If you leave it in "Testing" instead, add your
     Gmail under *Test users*; Google may then ask you to approve again every 7 days.
   - **Data access**: **Add scopes**, tick `.../auth/drive.file`, then **Save**.
6. Go to **Clients → Create client → Android**:
   - Package name: `com.rehan.superai`
   - SHA-1: paste the value from `SHA1_for_Google.txt`
   - Click **Create**. You don't need to copy anything back into the app.
7. Install the new SuperAI.apk on the phone. Then go to **Settings → ☁️ Connect Google Drive**, choose your
   Gmail and tap **Allow**.

**On a new phone:** install SuperAI.apk, go to Settings → Connect Google Drive and choose the same Gmail.
Your chats, memory, Forex School progress and settings come back automatically. You still need to import
the AI model file again, because it is 3-4 GB and isn't uploaded.

**Keep `superai.keystore` safe.** Back it up, for example to Google Drive. If it's lost, a new key means a
new SHA-1, which you must add in step 6, and updates won't install over the old app.
