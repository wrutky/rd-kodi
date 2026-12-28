# RD Library Search for Kodi

[Download the installable ZIP](https://raw.githubusercontent.com/wrutky/rd-kodi/main/rd-kodi.zip) · [Full setup guide](plugin.video.rdsearch/README.md)

Browse your own Real-Debrid account and Kodi library, filter by resolution and file size, and find episodes by season. Use the poster browser to explore public Cinemeta catalogs and open matching local or account files.

## Install on TV

1. Download **rd-kodi.zip** on your TV or transfer it by USB. Leave it zipped. GitHub's source archive includes development files and cannot be installed in Kodi.
2. In Kodi 19 or later, open **Settings → System → Add-ons** and temporarily enable **Unknown sources** if required.
3. Choose **Add-ons → Install from zip file** and select **rd-kodi.zip**. Turn Unknown sources off again after installation.
4. Open **Video add-ons → RD Library Search → Sign in to Real-Debrid** and follow the device prompts.

## Testing

The tests use simulated Kodi and Real-Debrid responses. Live playback and rendering on TV remain unverified. The optional profile PIN controls access within this add-on only.

Run these from the project directory with Python 3.

```sh
python3 -B test_search.py
python3 -B test_home.py
python3 -B test_episodes.py
```
