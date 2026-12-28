# RD Library Search for Kodi

[Download the installable ZIP](https://raw.githubusercontent.com/wrutky/rd-kodi/main/plugin.video.rdsearch-1.6.1.zip) · [Full setup guide](plugin.video.rdsearch/README.md)

Browse your own Real-Debrid account and Kodi library, filter by resolution and file size, and find episodes by season. Use the poster browser to explore public Cinemeta catalogs and open matching local or account files.

## Install or update on TV

1. In Kodi, open **Settings → File manager → Add source**. Enter `https://wrutky.github.io/rd-kodi/` and name it **RD**. You can also download **plugin.video.rdsearch-1.6.1.zip** separately and transfer it by USB. Leave it zipped. GitHub's source archive includes development files and cannot be installed in Kodi.
2. In Kodi 19 or later, open **Settings → System → Add-ons** and temporarily enable **Unknown sources** if required.
3. Choose **Add-ons → Install from zip file → RD** and select **plugin.video.rdsearch-1.6.1.zip**. Turn Unknown sources off again after installation.
4. Open **Video add-ons → RD Library Search**. Version 1.6.1 opens directly to the new TV interface or your profile picker. Press **Up** from the first poster row to reach the navigation bar.
5. For your account choose **Settings → Sign in to Real-Debrid** and follow the device prompts. Open **Settings → File browser** for resolution, size and Kids approvals. Only matching library titles are playable. This add-on cannot search all files cached by Real-Debrid.

## Testing

The tests use simulated Kodi and Real-Debrid responses. The full-screen interface was also tested in Kodi 21.2 on Linux. Android TV and live premium playback remain unverified. The optional profile PIN controls access within this add-on only.

Run these from the project directory with Python 3.

```sh
python3 -B test_search.py
python3 -B test_home.py
python3 -B test_episodes.py
```

## TV package

If Kodi reports an invalid structure, check the exact filename displayed above. Download that ZIP to the device or transfer it by USB, then select the local file under **Install from zip file**. An update can be installed over the existing add-on.

Run `python3 package.py` with ImageMagick installed to build a fresh versioned ZIP and its compatibility copy, `rd-kodi.zip`. The build encodes the full-size background as JPEG and updates the skin references inside the ZIP. Each new release needs a corresponding versioned filename in `index.html`.
