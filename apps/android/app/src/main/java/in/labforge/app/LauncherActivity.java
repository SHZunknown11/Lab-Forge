package in.labforge.app;

import android.net.Uri;

import androidx.browser.customtabs.CustomTabsClient;

import com.google.androidbrowserhelper.trusted.TwaLauncher;

/**
 * Opens the site full screen, as the library does, with two differences.
 */
public class LauncherActivity extends com.google.androidbrowserhelper.trusted.LauncherActivity {

    /**
     * Every launch tells the page it runs in the app, not only the one from the icon: a link to
     * the site opens in the app too, and Google Play doesn't allow report packs or an app download
     * to be offered there. The page takes the marker out of its address again.
     */
    @Override
    protected Uri getLaunchingUrl() {
        Uri url = super.getLaunchingUrl();
        if (url.getQueryParameter("app") != null) {
            return url;
        }
        return url.buildUpon().appendQueryParameter("app", "android").build();
    }

    /**
     * On a phone whose browser can't show the site full screen, use that browser's own tab. The
     * WebView is only for phones with no such browser: it can't pick files or save downloads.
     */
    @Override
    protected TwaLauncher.FallbackStrategy getFallbackStrategy() {
        TwaLauncher.FallbackStrategy chosen = super.getFallbackStrategy();
        boolean hasBrowserTabs = CustomTabsClient.getPackageName(this, null) != null;
        return chosen == TwaLauncher.WEBVIEW_FALLBACK_STRATEGY && hasBrowserTabs
                ? TwaLauncher.CCT_FALLBACK_STRATEGY
                : chosen;
    }
}
