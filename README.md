# RD Library Search for Kodi

[Install the update repository](https://wrutky.github.io/rd-kodi/repository.rdstream-1.0.0.zip) · [Manual ZIP](https://raw.githubusercontent.com/wrutky/rd-kodi/main/plugin.video.rdsearch-1.14.3.zip) · [Full setup guide](plugin.video.rdsearch/README.md)

Browse your own Real-Debrid account and Kodi library, filter by resolution and file size, and find episodes by season. Use the poster browser to explore public Cinemeta catalogs and open matching local or account files.

## Install or update on TV

1. In Kodi, open **Settings → File manager → Add source**. Enter `https://wrutky.github.io/rd-kodi/` and name it **RD**. You can also download **repository.rdstream-1.0.0.zip** separately and transfer it by USB. Leave it zipped. GitHub's source archive includes development files and cannot be installed in Kodi.
2. In Kodi 19 or later, open **Settings → System → Add-ons** and temporarily enable **Unknown sources** if required.
3. Choose **Add-ons → Install from zip file → RD → repository.rdstream-1.0.0.zip**. Turn Unknown sources off again after installation.
4. Choose **Install from repository → RD Stream Repository → Video add-ons → RD Library Search**. Choose **Install** or, for an existing installation, **Versions → 1.14.3 (RD Stream Repository)**. If Kodi asks to replace the manually installed add-on, choose **Yes**. When asked to remove all related data, choose **No** to keep your settings, profiles and history.
5. Enable **Auto-update** on the add-on information screen. Under **Settings → System → Add-ons → Updates**, choose **Install updates automatically** if desired. This setting applies to all eligible add-ons. Kodi checks periodically. Use **Check for updates** in the add-on browser side menu to check now.
6. Open **Video add-ons → RD Library Search**. Version 1.14.3 opens the profile picker by default. Press **Up** from the first poster row to reach the navigation bar.
7. For your account choose **Settings → Sign in to Real-Debrid** and follow the device prompts. Open **Settings → File browser** for resolution, size and Kids approvals. For titles outside your library, set up DMM below. This add-on cannot search all files cached by Real-Debrid.

## Browse by genre and find similar titles

Press **Up** from the first row and choose **Genres → Movies** or **TV shows**. Pick a category such as **Comedy**. Select **Load more** at the end of the row while more titles are available. From the first poster, press **Left** to jump to the end.

Open a catalog title and choose **Find similar** for other movies or shows with matching genres. Titles sharing more genres appear first within each batch. Press **Back** to return to the previous poster. Stopping or finishing a video also returns to your selection while RD Stream is running.

The Czech profile starts with local and curated picks, then offers online discovery with Czech audio prioritized and English as a fallback. Check the selected file for audio availability. Kids browsing and similar titles stay within the profile’s age-filtered recommendations and library.

## Combine sources in one list

**MediaFusion phone pairing** — Open Adults → Settings → Search providers → MediaFusion → Pair directly with phone. Choose ElfHosted or your trusted HTTPS server. If the server requires authentication, use a private manifest URL or a MediaFusion server API key supplied by the operator. Never enter a Real-Debrid key in the server key box. RD Stream sends the server key only when requesting a code and does not save that key. On the same server open /app/configure, configure Real-Debrid and use Link Kodi with the TV code. Signed-in users can find Link Kodi under Integrations. The resulting private configuration is saved in plain text in Kodi settings.

**Comet shortcut** — In Adults → Settings → Search providers → Comet, choose **Pair directly with phone**. Leave the TV code visible. On your phone open https://comet.feels.legal/configure, configure Real-Debrid and press **Setup Kodi**. Enter the new RD Stream code and wait for confirmation on the TV. This works without installing the Comet add-on. The private configuration is saved in plain text in Kodi settings. Do not share codes, configuration links or logs.

1. Configure [Comet](https://github.com/g0ldyy/comet/tree/main/kodi) or [MediaFusion](https://github.com/mhdzumair/MediaFusion) with a trusted HTTPS instance and your own debrid connection. Either can work independently. Your RD Stream or DMM login is never forwarded to these providers.
2. Open **Adults → Settings → Search providers**. Select each provider and choose **Use configured Kodi add-on** to read its connection locally. Alternatively enter its private configured HTTPS URL ending in `/manifest.json`. Check the server name before confirming. To disconnect, choose **Turn off**.
3. Choose a movie or an episode, then **Find sources** if you have a library copy. Adults and Czech send IMDb IDs and episode numbers to each enabled service. Allow DMM source controls to include its linked Real-Debrid Cast results. Kids keeps the standard age-checked DMM flow.

The picker combines supported HTTPS playback links, removes identical URLs and labels each provider. Different links to the same release can remain. No five-link cap is applied to the combined list. Each provider controls its own limits, availability and indexing. Configure cached-only results at the provider if desired. Selecting an uncached release may initiate a download through your provider. Use only material you are authorized to access.

The integration uses the stream interfaces documented in the source of [DMM](https://github.com/debridmediamanager/debrid-media-manager), Comet and MediaFusion. It does not host their indexes. P2P-only results, alternate playback hosts, password-protected instances needing extra HTTP headers and external actions are excluded or unsupported. Language tags may be missing or inferred from filenames. **Refresh links** keeps previous results for any provider that fails.

Private URLs can grant account access. Manually entered configurations are stored in plain text in Kodi settings. Linked mode reads the other add-on’s current configuration on each search. Protect your Kodi logs, backups and playback history as they can contain sensitive URLs.

## Find sources with Debrid Media Manager

1. In Kodi File manager, add `https://debridmediamanager.com/repo/` as **DMM**.
2. Choose **Install from zip file → DMM → repository.dmm-1.0.0.zip**. Then select **Install from repository → DMM Repository → Video add-ons → Debrid Media Manager → Install**. Restore Unknown sources to off.
3. In RD Library Search select a movie, or a show followed by a season and episode. If a library copy exists, select **Find sources**. Accept **Link now** in DMM and follow the phone pairing instructions. Sign in to Real-Debrid on DMM and link only accounts you want to use. DMM handles pairing separately from RD Library Search.
4. In Adults or Czech, choose **Yes** when prompted to use your linked DMM Real-Debrid Cast connection. RD Stream sends the IMDb ID and episode numbers to DMM. It remembers consent separately for each profile. Disable the corresponding setting in RD Library Search to be asked again. Decline for the standard DMM picker. Kids retains the standard picker for approved titles.

If a source freezes at startup or shows broken blocks, try **Sort and filter → Sort → TV compatibility → Show results** in the combined source list. This favors H.264/AVC up to 1080p and smaller files within each audio priority, using provider labels. Tags can be wrong. The sort keeps other formats available. Kodi decoder settings stay unchanged.

When Kodi reports video but its clock has not advanced three seconds after 35 seconds of startup, RD Stream offers **Stop video** or **Keep waiting**. The prompt closes after 15 seconds and leaves the player running. Stop returns to the poster so you can select another file. If audio and the clock advance while the picture is frozen, stop manually and try a different encode.

Choose **Sort and filter → Sort → Resolution then size (high to low) → Show results** for 4K first, then 1440p, 1080p and lower resolutions. Within each resolution, larger files appear first. Unknown values come last. Only the Czech profile prioritizes Czech audio. Adults start with all languages together. For a single ranking across languages, set **Audio priority → Any**. Resolution and size are based on provider labels and cannot guarantee picture quality.

**Sort and filter** offers small files first, highest resolution first, optional Czech or English source priority, maximum size and exact resolution. Unknown values are excluded when a matching filter is active. Reset filters restores the profile defaults. These preferences last for the current search. Audio priority sorts sources. Only Czech automatically attempts track switching.

**Refresh links** repeats the same lookup after at least five seconds and keeps your filters. The free DMM Cast service returns up to five shared RD links plus any personal casts it includes. Refresh does not give a new page of links. RD Stream does not query your folders or downloads for this list.

**Find more** uses the official DMM add-on. Scan its QR code with a phone signed into DMM, choose a release you have rights to access and press **Cast**. Kodi waits for the selected release. Availability varies. Use **Standard DMM picker** for other paired services or DMM’s own language settings.

## Recent and trending titles

The Adults home screen adds six rows. Movies and TV shows each have a **Trending** row ranked by the Trakt popularity score supplied by Cinemeta, and a **Recent** row for release dates in the last 90 days. A series uses its premiere date. **New in cinemas** matches [TMDB’s now-playing chart](https://www.themoviedb.org/movie/now-playing) to Cinemeta titles by TMDB ID. **New on DVD** uses the [US DVD calendar](https://www.dvdsreleasedates.com/) for the past four weeks and requires an explicit DVD listing. Dates and selection vary by region.

These are discovery lists. A cinema or DVD listing does not guarantee a playable copy. The add-on caches the extra public feeds for six hours and can use saved responses for up to seven days during outages. Empty rows are omitted. Kids and Czech retain their own filters.

This product uses TMDB’s public now-playing chart but is not endorsed or certified by TMDB.

## Recent searches

Open **Search** to repeat a query or choose **New search**, **Delete a search** or **Clear search history**. With no history the keyboard opens directly. Clearing the list asks for confirmation.

RD Stream keeps the last 20 distinct nonblank terms per profile on this Kodi device. Adults and the file browser share a list. File searches ask for resolution and size again. Kids and Czech each have their own list and always search the current filtered catalog. Anyone who switches profiles can see that profile’s history. Clearing it leaves Kodi playback history, DMM and Real-Debrid records unchanged.

## Czech audio profile

Choose the Czech flag. This unrestricted profile shows Czech audio matches from your scanned Kodi library and linked Real-Debrid download history first. The first download scan can take time. Cancel to see partial results. A DMM connection alone does not grant access to download history.

Even with an empty library you can browse 89 curated titles, including Czech films, fairy tales, series and international favorites. Search by Czech or original name with or without accents. If nothing matches, you can choose to send the search to Cinemeta. A catalog entry does not guarantee a playable copy or Czech dubbing.

Select **Find sources** and choose **Yes** to let RD Stream use the Real-Debrid Cast connection from your paired Debrid Media Manager add-on. It sends the title ID and episode details to DMM and remembers your consent. RD Stream does not save the Cast URL or change global DMM settings. To withdraw consent, turn off **Czech profile · use linked DMM Real-Debrid Cast for audio ranking** in RD Library Search settings and decline future prompts.

Sources tagged with Czech audio appear first, then English, then other or unconfirmed tracks. Subtitle tags do not count. If you decline, have no paired RD connection or receive no eligible sources, the standard DMM flow handles the search without this sorting. During playback the player tries Czech, then English on the selected file. Tags can be missing or describe commentary. Check **Audio settings → Audio stream** to switch tracks.

## Anime and audio

Press **Up** from the first row and select **Anime**. The tab contains 35 curated titles, split into movies, series and genre rows. Kids sees only age-eligible titles (14 at age 12). See `resources/anime.json` for the US rating sources. Unrated anime stays in Adults.

For Kodi library movies and episodes, the add-on shows audio languages from Kodi’s scanned track metadata. When choosing a DMM source, check the second line for language names. In Debrid Media Manager, open **Settings → Playback** to choose a preferred language or hide releases known to lack it. Unknown tracks can still appear. During playback, open Kodi’s audio settings to inspect and switch tracks. A filename or subtitle language cannot establish which audio tracks a file contains.

## Kids recommendations

Kids starts at age 12. Existing profiles retain their selected age. Change it under **Adults → Settings → Manage profiles → Change Kids age**. Switching to Adults requires no PIN. Anyone with the remote can switch profiles and change the age. This update removes old profile PINs and preserves ages and file approvals.

Kids includes 97 family picks plus age-eligible anime. The add-on checks US certificates before displaying recommendations and prioritizes titles for the selected age. TV-Y7 starts at 7, PG and TV-PG at 10. The files in this release include title metadata from Cinemeta and US certificates with source links from Rotten Tomatoes in `resources/kids.json`. These are fixed recommendations, independent of watch history.

Select a recommended movie or episode to open DMM. A series rating covers all episodes and specials. Availability and the actual files returned depend on DMM. File approvals grant access only to the approved file. DMM pairing, casting and the separate DMM add-on are outside this profile filter.

## Testing

The tests use simulated Kodi and Real-Debrid responses. The full-screen interface was also tested in Kodi 21.2 on Linux. Android TV and live premium playback remain unverified.

Run these from the project directory with Python 3.

```sh
python3 -B test_search.py
python3 -B test_home.py
python3 -B test_episodes.py
```

## TV package

If Kodi reports an invalid structure, check the exact filename displayed above. Download that ZIP to the device or transfer it by USB, then select the local file under **Install from zip file**. An update can be installed over the existing add-on.

Run `python3 package.py` with ImageMagick installed to build a fresh versioned ZIP and its compatibility copy, `rd-kodi.zip`. The build encodes the full-size background as JPEG and updates the skin references inside the ZIP. Each new release needs a corresponding versioned filename in `index.html`.

For each release bump the plugin version in its addon.xml, update the version in the guides and index.html, then run the build. Publish the entire generated repo/ changeset including addons.xml, checksums and versioned packages together with the root ZIPs and source. Keep old package URLs intact. The repository version changes only when its own manifest changes. Kodi follows the installed repository origin, so use Versions to switch from a manual ZIP.
