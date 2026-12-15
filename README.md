<p align="center"><img src="static/logo-full.png" alt="Film Tagger" width="420"></p>

# Film Tagger

**A private, local web app for cataloguing and richly tagging your own film and scene collection.**
Point it at the folders where your video files live. It builds a searchable catalogue with posters and metadata, and lets you tag films in as much detail as you like, by hand or with help from AI. It runs entirely on your own computer. It is a catalogue, not a video player.

> **New to this? See [INSTALL.txt](INSTALL.txt)** for step-by-step Windows setup: download `FilmTaggerSetup.exe`, double-click, done. No Python install or admin rights needed.

**Contents:** [What's new in v1.6.0](#whats-new-in-v160) · [What's new in v1.5.0](#whats-new-in-v150) · [What's new in v1.4.3](#whats-new-in-v143) · [What's new in v1.4.2](#whats-new-in-v142) · [What's new in v1.4.1](#whats-new-in-v141) · [What's new in v1.4.0](#whats-new-in-v140) · [What's new in v1.3.5](#whats-new-in-v135) · [What's new in v1.3.4](#whats-new-in-v134) · [What's new in v1.3.3](#whats-new-in-v133) · [What's new in v1.3.2](#whats-new-in-v132) · [What's new in v1.3.1](#whats-new-in-v131) · [What's new in v1.3.0](#whats-new-in-v130) · [What's new in v1.2.16](#whats-new-in-v1216) · [What's new in v1.2.3](#whats-new-in-v123) · [What's new in v1.2.2](#whats-new-in-v122) · [What's new in v1.2.1](#whats-new-in-v121) · [What's new in v1.2.0](#whats-new-in-v120) · [What's new in v1.1.2](#whats-new-in-v112) · [What's new in v1.1.1](#whats-new-in-v111) · [Porn Scenes features](#porn-scenes-features) · [At a glance](#at-a-glance) · [Quick start](#quick-start) · [Feature guide](#feature-guide) · [Screenshots](#screenshots) · [Install](#install) · [Privacy](#privacy) · [Release history](#release-history) · [License](#license)

## What's new in v1.6.0
Poster Gallery for every film, Pretty Girls photo sets on performer profiles, Favorites, Blur fill for posters, English JAV metadata, and Film Tagger in its own app window.

### Posters
- **Poster Gallery:** each film can keep a `<video name> - POSTERS` folder beside the video, named like its GALLERY folder. In **Find Posters**, save any TMDB poster into it at full size, save the current main poster into it, or pick a saved poster as the main poster. Files you drop into the folder by hand show up too. Duplicates are skipped and nothing there is ever overwritten or deleted.
- The POSTERS folder moves and renames with the video (Rename file & folder, scene renames, Upgrade, Relocate), and **Delete files** lists it with the film.
- **Find Posters** shows bigger thumbnails and a large preview before you pick.
- **Blur fill to 2:3** (Edit poster): puts the sharp original over a blurred, darkened copy of itself to make a proper poster shape. Choose top, centre or bottom, preview it, then save. The previous poster is backed up.
- Scenes and films that share a folder get their own `<video>-poster.jpg` copy, which travels with renames and upgrades.

### People
- **Pretty Girls:** a performer's profile has an **📥 Add sets** window. Paste ViperGirls thread or post links (one per row), then use **Download all**, **Stop** or **Back to profile**. Each set goes into its own subfolder of her profile gallery. Cards update live while sets download, a set can be linked to a film, and a set that's already downloaded is never fetched twice. There's no login and no Cloudflare bypass, so a blocked download is reported on its row.
- The profile gallery shows downloaded sets as cards with a search box, and loose photos stay in the main Gallery.
- Person names are real links, so right-click, middle-click or Ctrl+click opens the profile in a new tab. Profile credits list newest first.
- Heights always show as feet and inches with cm in brackets, for example 6′1″ (185 cm).

### Favorites
- A ♡ heart for films and scenes, in the Edit window and in the right-click menu (it applies to every selected card). The toolbar has a **Favorites** filter, and Favorites appears on the Dashboard.

### Porn Scenes and JAV
- **JAV metadata** by product code from R18.dev, FANZA and JavDB, with actress profiles from Minnano-AV. Titles, studios and names always come out in English, and the Japanese is kept as Original Title.
- **ThePornDB:** every match runs as one Hard Match pass (apply, then studio, rename/move and flag). This fixes Soft Matches left by the scan, and a Load of a new id no longer keeps the old parent studio.
- **Find Gallery** no longer stalls at "Resolving image host links". It handles imx.to's current layout and skips and reports links that fail. The Edit window shows the gallery buttons as soon as a download finishes.
- A new or changed gallery moves the scene to the top of the **Last edited** sort. The "N file(s) waiting" rename count updates after every rename.

### Window
- Film Tagger opens in its own Chrome app window, without tabs or an address bar, using its own Chrome profile in the Film Tagger data folder, so it gets its own taskbar button. Without Chrome it opens in your default browser as before.
- The toolbar is laid out in two tidy rows and no longer wraps unpredictably on smaller screens.

## What's new in v1.5.0
Rename a film's file and folder in one click, Load Classic Porn details from IMDb, IAFD or the Adult Film Database, a fuller cast list, and a more reliable Find Gallery.

### Files and library
- **Rename file & folder** (Edit window) renames the video and its folder to the standard Title (Year) form, for any film, not only scenes.
- **Relocate file** repoints an item at a video you've already moved or renamed outside the app. It updates the path, size, fingerprint and gallery link only — it doesn't change tags, ratings or other metadata, and it doesn't start a new lookup. If an empty scan-duplicate appears, it offers to merge it after you confirm.
- **Remove from library** now asks whether to **Remove & keep out** (same as before: it stays in Removed items) or **Start over (re-add fresh)**, which drops the item without blocking the file and rescans its library folder so it comes back as a new item with the usual TMDB lookup.
- **Upgrade file** now always moves the new video into the film's folder under its standard name, and permanently deletes the old file after a successful upgrade.

### Classic Porn Load
- An **IMDb Load** button next to the IMDb id field fills title, year, director, cast and other details from IMDb. It still works when IMDb shows its bot check, and Classic Porn Load no longer needs an IMDb id first.
- After IMDb, Load can try **IAFD** and then the **Adult Film Database**.
- The id row in the Edit window no longer gets squished, and Load still works when the IMDb field is blank.

### Cast
- TMDB credits now keep the **full cast**, not just the top names. Use **Show all** to see everyone.
- If a film already had an expanded cast with missing character names, those names are filled in.

### Posters and galleries
- **Find Posters** now requests every TMDB poster language, so Italian and other posters that were hidden before can appear. If the request fails, you see the real network error (timeout, DNS, and so on) — not a TMDB URL or API key.
- **Find Gallery** keeps the file count updating during a long download, and if one host has deleted the file it tries another upload in the same thread instead of stopping with a false "host deleted" error.

### People and views
- Opening **People** after Dashboard starts a fresh name search, so a previous search no longer hangs or sticks.
- **Dashboard** and **Home** reset every view, so you don't come back to a leftover filter or panel.
- A TMDB refresh on a person page no longer overwrites a ThePornDB or manual profile that a background lookup set in the meantime.
- Insights can load again: Film Tagger now honours ThePornDB's 25-item page limit.

### Other
- **Tag now with my AI** has been removed from the selection bar, right-click menu and Edit window. Use **Smart tagging (AI)**, which queues films the same way.

## What's new in v1.4.3
AI upscaling in the image editor, scroll-wheel zoom, a one-click fix for videos filed as scenes by mistake, and an orange flag you can trust.

### Image editor
- **✨ Upscale 2× / 4×** (Edit poster and gallery Edit) uses [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) on your own graphics card, with no cloud service. You see a preview first, and nothing changes until you Save. The original is always kept.
- A **Detail** slider (shown after an upscale) brings back the original's grain and skin texture if the AI result looks too smooth.
- Real-ESRGAN isn't bundled. On Windows, the first click on Upscale offers to download the official release (about 45 MB). Its size and SHA-256 are checked before it's unpacked into the Film Tagger data folder.
- **Scroll-wheel zoom** toward the mouse pointer in the image editor, on the poster in the Edit window, and on person page and Needs ethnicity photos. Drag to pan, and double-click to fit. In the image editor, when you're zoomed in, a plain drag pans, Shift+drag moves the crop box, and the corners still resize it.

### Porn Scenes
- **The orange flag now means one thing:** the file isn't at its standard name and studio folder yet. No flag means the file really was renamed. Hover over the flag to see why.
- The Sort menu has **Soft Matches (Orange flag)** and **Hard Matches**.
- **Not a scene: move to Classic Porn** (scene Edit window) moves a full film filed as a scene into `Classic Porn\Title (Year)\` in one step. The same entry keeps its rating, tags, cast and watched status, gets a TMDB match, and its Date added becomes the time of the move. You don't need to copy, delete or rescan anything.

## What's new in v1.4.2
A Saturation slider in the shared image editor, Ask a question removed from Reports and Settings, and cleaner tags and ethnicity labels.

### Image editor
- **Saturation** is now in both **Edit poster** and gallery **Edit**. All the way left is black and white, the middle is no change, and all the way right doubles the colour.

### Tags and ethnicity
- Cross-category duplicate tags (the same tag under two categories) are merged, and a category you set by hand now sticks: scans and smart tagging reuse the existing tag instead of creating a split in the old category.
- More Wikidata ancestry labels fold into the main Ethnicity groups. People whose labels land in two different groups go to *Needs ethnicity review*.

### Other
- **Ask a question** has been removed from Reports and Settings.

## What's new in v1.4.1
More reliable person pages, ThePornDB movies as well as scenes, a From Gallery poster button for Mainstream films, and one shared image editor for posters and gallery photos.

### Person pages
- ThePornDB lists load in parallel, retry after timeouts, and render as you scroll — no more hanging on "still loading," and the page no longer flashes.
- Person pages now include ThePornDB **movies as well as scenes**, so large catalogues finish loading.
- **Credited with** searches the full ThePornDB catalogue, even for people you don't have a title with.

### Posters and galleries
- Mainstream films with a stills folder get the same **📷 From Gallery** button as scenes (the old Open stills folder button is gone from those titles).
- **Edit poster** and gallery **Edit** now share one editor: crop, rotate, flip, contrast, brightness, gamma and sharpen. Lock 2:3 starts on for posters and off for gallery photos. Originals and hand-picked posters stay protected.

## What's new in v1.4.0
Critic scores, IMDb-checked years, TV miniseries as films, person renames, a photo darkroom for galleries, and performer galleries — everything since v1.3.5.

<p align="center"><img src="docs/screenshots/23-metacritic-imdb-id.png" alt="Edit window for Alien (1979) with Metascore 89, User score 8.9 and IMDb id tt0078748" width="760"></p>

### ⭐ Metacritic scores
- **Metascore and User score** on every film in your *Movies* library, right under the rating in the Edit window, colour-coded green / yellow / red like Metacritic. Each score links to its critic or user reviews page.
- Scores are looked up quietly in the background, cached for 30 days and rate-limited. A festival-vs-theatrical year one off still matches when the title is exact and unique; a cached "not found" is retried after a day.
- Wrong match? Paste the right **Metacritic slug or URL** in the Edit window. Classic Porn and Porn Scenes are never looked up.

### 🎬 Release years checked against IMDb
- Film Tagger downloads IMDb's free, non-commercial **title.basics** dataset (about 2.5 million titles) into its own `imdb_years.db` next to your library and refreshes it weekly. Your library database is not touched by the download.
- **New TMDB matches** get the IMDb year automatically when TMDB is off by one (a year you typed by hand is never changed).
- **Library & Settings → Scanning & Matching → Check years against IMDb** lists existing films whose year is off. A **year fix** is only offered when the film already has *its own* IMDb id, the IMDb title matches and the gap is at most one year, so a different film that just shares a title is never "fixed".
- Everything else goes under **IMDb link may be the wrong film**: listed for you to look at, with no Apply checkbox.
- **Apply selected** first shows a preview of every rename: the film folder, the video and its subtitle sidecars (`.srt`, `.en.srt`, `.forced.srt` and other language tags) all move to the standard `Title (Year)` name. If a rename can't be done (file in use, name taken), that film is skipped and its year stays as it was. Every move is logged to `_filmtagger_renames.csv`. *Save list to Desktop CSV* exports the list.

<p align="center"><img src="docs/screenshots/24-imdb-year-check.png" alt="Check years against IMDb in Library and Settings, showing the wrong-link list for the Movies library" width="900"></p>

### 🆔 IMDb id on every film
- The Edit window has an **IMDb id** field in every library, validated (`tt` + digits, or paste any imdb.com link) and shown as a link to the IMDb page.
- **Load** next to the IMDb id (movies and Classic Porn, not scenes) looks the film up on TMDB by that id first. If TMDB has it, details load the same way as the TMDB Load button (including a rename to `Title (Year)` when that path would). If TMDB has no match, title, year, release date, runtime, directors, cast (with character names when IMDb shows them) and poster are read from IMDb's public title page (JSON-LD, then `__NEXT_DATA__`, then og:/title tags), or the mobile or credits page. If IMDb serves a bot-check interstitial instead of the title page, Load uses IMDb's public suggestion feed for the title, year and billed names. For Classic Porn, if TMDB has no match, Load then looks the title, year, original title and alternate titles up on IAFD (iafd.com) and, after that, Adult Film Database (adultfilmdatabase.com), and fills only blank, non-hand-edited fields (director, the rest of the cast, runtime, studio, release date, alternate titles, and a blank IMDb id when IAFD lists one). A wrong year or an ambiguous title is left alone and the candidates are shown so you can pick one. The result says which source each field came from. Box covers from these sites are never downloaded, and these paths never rename the folder. Classic Porn films with no IMDb id still have a Load from IAFD/AFDB button. Hand-edited fields and a custom poster are left alone.
- New TMDB matches store the IMDb id only when the TMDB match is solid and IMDb's own title agrees — never from a title-only search. **Fill missing IMDb ids** (Library & Settings) backfills the rest of the library in the background.
- An id you type by hand is locked: TMDB refreshes and backfills never overwrite it.

### 📺 TV movies and miniseries are films
- IMDb and TMDB file made-for-TV films and miniseries under TV, but in Film Tagger they are films: *Jesus of Nazareth*, *Storm of the Century*, *IT* (1990), *Salem's Lot* (1979) and friends now match properly.
- When there's no solid TMDB movie match, Film Tagger tries TMDB's TV search, keeps the title a film, and remembers which side it came from so later fetches use the right source. The IMDb dataset includes TV movies, miniseries and specials, with theatrical movies preferred when a title is ambiguous.
- **Character names on hover** work for miniseries too (from TMDB's full series credits), and person pages link those titles to the right TMDB page.

<p align="center"><img src="docs/screenshots/25-miniseries-character-hover.png" alt="Storm of the Century (1999) in the Edit window, hovering Colm Feore shows 'as Andre Linoge'" width="760"></p>

### 👤 Rename a person
- **Edit profile** now has a **Name (primary)** field, and every alias has a **make primary** link. The old name becomes an alias automatically, film credits follow the rename, and searching the old name still finds the person.
- If the new name already belongs to someone else, Film Tagger stops and suggests **Merge** instead.

<p align="center"><img src="docs/screenshots/26-person-edit-name.png" alt="Colm Feore's person page with Edit profile open, showing the Name (primary) field" width="900"></p>

### 🎨 Photo editing in galleries
- Open any gallery photo and click **Edit** for **Contrast**, **Brightness**, **Gamma** and **Sharpen** sliders with a live preview, plus **Reset**, **Cancel** and **Save**. Great for faded, hazy '70s stills.
- The first save copies the original into an `_originals` folder next to the photo (never shown in the gallery, never deleted), so **Revert to original** can always undo your edits.

<p align="center"><img src="docs/screenshots/27-gallery-photo-edit.png" alt="Edit photo window with contrast, brightness, gamma and sharpen sliders on a public-domain NASA photo" width="900"></p>
<p align="center"><img src="docs/screenshots/28-gallery-before-after.png" alt="Before and after: a hazy photo, then the same photo with more contrast and sharpening" width="900"></p>

### 📷 Performer galleries
- Link a **photo folder to a person** (Edit profile → Gallery folder, or automatically by name or alias). Their Person Profile shows a **Gallery** grid with a full-screen viewer (zoom, arrow keys).
- **Hide from gallery** on any thumbnail or in the viewer hides a photo without moving or deleting the file; *N hidden, show* lets you see and unhide them.

### 🛠️ More improvements and fixes
- **Links are readable everywhere**, including visited links, in the app's light blue.
- **Ethnicity:** Wikidata ancestry labels (for example Irish Americans) fold into the main Ethnicity groups; people with two or more main groups go to *Needs ethnicity* with the Wikidata listings shown. The Ethnicity field is a real dropdown picker.
- **Soft match:** a scene whose video was replaced or re-encoded outside the app, but already has its standard name, is relinked on Save, Load or Fix names.
- **Find Gallery:** full-size images straight from imx.to, pixhost, imagetwist and vipr.im thumbs; clearer messages for Cloudflare-protected hosts and unreadable page formats; better TeamSkeet-network searches.
- **Library picker** reopens at the top, and picking a library scrolls the grid to the first title.
- **Cast roles:** fixes for NFO files that list crew jobs, Jr. names, and full TMDB cast for hover tips; empty cast is filled library-wide.
- **Release date** sorts newest first; **Delete files** works on a multi-selection.
- **Installer:** Pillow is bundled for photo editing, every program module is included, and the build stops if the app's page has a script error.

## What's new in v1.3.5
Jewish ethnicity, safer Delete files, and cast character names on hover — everything since v1.3.4.

### 👥 People
- **Jewish** is in the Ethnicity dropdown and Needs ethnicity quick-tag (press **J**). Wikidata values such as Jewish people, Ashkenazi, Sephardi and Mizrahi map to Jewish on fill; hand edits stay untouched.
- **Ancestry fold:** Wikidata heritage labels such as Irish Americans, Korean Americans or Cherokee fold into a main Ethnicity group on fill (and on existing unlocked values). Nationality-style labels (French people, Americans, Irish people) stay as published. If two or more main groups remain, the person is not auto-assigned: they appear in Needs ethnicity with the Wikidata listings next to the photo, and a tag you pick there is a locked hand edit. Somali, Ethiopian, Eritrean, Nubian and other Horn of Africa groups map to Black.

### 🗑 Delete files
- **Delete files and remove from library** now removes the film's whole folder and everything in it (videos, Poster.jpg, nfo, stills, extras, subfolders), permanently. The confirm dialog names the folder first.
- Falls back to deleting just the video and its stills when the folder is a library root, a drive, Desktop, the install folder, Film Tagger Data, or holds another library item. Never follows junctions or symlinks. Custom posters in Film Tagger Data move to `posters/backup/`.

### 🎭 Cast
- **Hover a cast name** in a film's Edit window to see the character they play (for example "as Dean Corso"). Click still opens the person page.
- Character names come from TMDB (top cast) and from NFO `<actor><role>` when present. A resumable background job fills the library; hand-locked values are kept.

## What's new in v1.3.4
People ethnicity, safer library art, stills that keep their shape, and a faster Edit window — everything since v1.3.3.

### 👥 People and Ethnicity
- **Ethnicity** on Edit profile (protected hand edit), the person page and the side panel. Search matches ethnicity and nationality; an Ethnicity filter with counts sits on All people and stays in effect on every tab inside Mainstream / Porn.
- **Add-only fill** from ThePornDB and Wikidata (never inferred from photos, names or nationality). A resumable background job fills existing profiles; hand edits keep source *manual* and are never overwritten.
- **Needs ethnicity** tab in Mainstream / Porn: one-at-a-time quick tagging (keys 1–9 / O / S / U, or a grid), photo and most credits first, Skip with Reset skips, and Undo.
- **Find birth date** on the person page itself when no birth date is set (was only inside Edit profile).
- **People search autofocus:** opening People puts the cursor in the search box.

### 🖼 Library art and stills
- **Library art lives outside the install folder:** custom posters, person photos and `films.db` sit in `%LOCALAPPDATA%\Film Tagger Data`, so an update, reinstall or install move cannot wipe them. An existing install\data library is copied once on first run.
- **Copy custom poster / person photo** into the video folder (and into the person folder) without overwriting foreign art already there.
- **Make stills keep the source aspect ratio** (including anamorphic video via SAR). Gallery thumbs no longer force a 2:3 crop.

### 🛠️ Fixes and Classic Porn
- **Faster Edit / clicks:** opening a title no longer waits on a disk scan of its gallery folder. That probe could stall for ~20–30s on a waking or busy drive and pin the browser’s few connections to localhost, so every UI action felt hung. Gallery counts still refresh in the background; Edit opens from the cached values.
- **Classic Porn MPAA:** NC-17 variants map to **X** for Classic Porn only (Movies and Scenes keep NC-17).

## What's new in v1.3.3
People, birth and death dates, stills and MKV titles — everything since v1.3.2.

### 👥 People
- **People** replaces the top-bar **Performers** label (same place, same shortcuts). Opening it clears the search box and results, like Home and Dashboard.
- **Gender** on Edit profile (Female / Male / Non Binary / Transgender Female / Transgender Male / Unknown). Filled add-only from TMDB and ThePornDB; a one-off background job fills existing profiles.
- **Find birth date:** checks ThePornDB, TMDB, Wikidata and Wikipedia against your library titles, with a review popup from Needs attention, Find all, the side panel and Edit profile. Accept saves a protected hand edit.
- **Recently added** shows only after you pick Mainstream or Porn (filtered to that category). Cards without a photo build in the background and swap in place.
- **Happy Birthday!** and **In memoriam** rows on People (and filtered by category). Death dates are filled add-only from Wikidata and TMDB, with a Death date field and an RIP marker on the person page.

### 🎞 Stills and MKV
- **Make stills** asks how many (10 / 20 / 40) and, when the folder already has images, whether to Add to existing or Replace (Replace moves old images into a backup subfolder; nothing is deleted). A done toast shows the count and **Open folder**.
- **Movie MKV titles:** regular (non-adult) `.mkv` files get the container title `Title (Year)`. Written automatically when you save title/year or fetch from TMDB, from a **Write MKV title** button in Edit, or in batch under Library & Settings (dry-run first). Files are never renamed or moved.

### 📊 Person page
- Click a year's **blue** (in your library) bar on the Career timeline to show only that year's credits below. Click it again or the chip's × to clear.

## What's new in v1.3.2
A new **Performers** section, smarter people lists and a batch of fixes.

### 👥 Performers
- **Performers section** in the top bar: search, tabs and a side summary panel with stats, busiest year, career timeline, top studios and co-stars. Clicking a card opens the panel without leaving the list.
- **Fast panel:** it opens at once, loads co-stars separately, and has **Open full profile** right under the photo.
- **Mainstream / Porn split:** Performers opens with just the search box. Pick **Mainstream** or **Porn** to see that group's Built profiles, and click the button again to clear it. Search covers everyone.
- **Needs attention:** lists people missing a birth date, photo, gender or ThePornDB/TMDB link, with a badge for each missing item, filter buttons with counts, and the most scenes first.
- **Built profiles cards:** photo cards with total scenes, busiest year, years active and average per year.
- **Group by and Order groups:** group Built profiles by studio / label or by site, in collapsible sections ordered by most scenes, A–Z, Z–A or most performers.
- **Favorites and star colors:** star people on their page (hollow yellow ☆ / filled fuchsia ★) and find them under Favorites.

### 🏷️ Library
- **Partial tag search:** sidebar tag boxes match part of a tag name ('object' finds 'Object insertion').
- **Sidebar collapse:** Home and Dashboard collapse the Tags sidebar and scroll it back to the top.
- **Save & scan toast:** the scene report shows as a non-blocking toast instead of a pop-up.
- **Sharp Make stills:** saves only sharp frames and skips motion blur, fades and black frames.

### 🛠️ Fixes
- **Timeline fix:** a person's career timeline always fills in after a background ThePornDB load.
- **Protected person photos:** a hand-set photo is never replaced by a refresh or profile build.
- **Person edit window fix:** it stays open until you click Close or Save.

## What's new in v1.3.1
- **Built profiles list:** a sortable table of everyone whose profile you've built (total scenes, busiest year, years active, average per year).
- **One-click profile build:** the person page now waits for the ThePornDB scene list to finish loading, then refreshes Insights and graphs on its own.
- **Career info in the background:** a *Not opened yet* list and a background ThePornDB job that fills in people's career info.
- **Safer TMDB matching:** scene performers are never matched to a non-adult TMDB person with the same name.
- **Make stills:** saves about 20 full-size frames from a title's video as its gallery, picking only sharp frames (no motion blur, fades or black frames). The Edit window's **📷 From Gallery** button uses any still as the poster.
- **Hand-set person photos are protected:** an uploaded, URL or cropped photo is never replaced by a refresh or profile build, and a replaced photo goes to a backup folder instead of being deleted.
- **Person edit window stays open** until you click Close or Save. Background refreshes no longer close it or lose what you typed.
- **Home and Dashboard reset the Tags sidebar:** categories collapse, cleared tags disappear and the sidebar scrolls to the top.
- Also: **Upgrade file** to swap a video for a better copy while keeping all its data, **studio pages** and a Studios list, tag counts and people search that follow the picked library folder, protected custom posters, better birth-date lookups for queued films, and scene file names that no longer turn a whole title into a performer.

## What's new in v1.3.0
A big one: a new **Dashboard** you can click into, **Reports** with plain-English questions, and full **release dates**.

![Dashboard overview](docs/screenshots/19-dashboard.png)

### 🏢 Studio pages and the Studios list
- **Every studio has its own page:** logo, country (with flag), headquarters, parent company and description from TMDB (scene studios: the ThePornDB site), aliases, years active (first to last title in your library), and how many of its titles you have against its whole catalog (*You have 42 · TMDB lists 85*).
- **Insights like a person page:** career timeline (Bar or Line, *In library* or *All films* with the titles you don't have in grey), top genres, top directors (with a link to their page), regular performers (adult titles count only performers with a known birth date who were 18+ at release), countries, decades, tags and other studios on the same titles. Every bar and tile opens exactly those titles with **Show these titles**.
- **Titles list:** *In library* or *All films*; titles you don't have open on TMDB or ThePornDB.
- **✎ Country** and **+ Alias** on the page; hand-edited countries and TMDB company ids are never overwritten. The country is TMDB's origin country, your hand edit, or, when TMDB has none, the most common production country of its titles (marked *inferred*).
- **Studios list:** *Search in: Studios*, or **All studios →** on the Dashboard's Top studios card. Studio, country, years active, in library / total; sort by any column, filter by country, and it follows the library folder you pick (like People search).
- **Studio names everywhere open the studio page:** film details, the list view, and a small studio icon next to names in Top studios cards, drill-downs and Reports.
- Countries, logos and catalog sizes are looked up in the background (rate-limited, resumes after a restart, never blocks the app); the catalog itself loads when you open a studio and is cached. Offline, the pages simply show your library.

### 📊 Dashboard
- **Opens with an overview of your library:** totals, titles by decade, top genres, countries and directors, recently added, *On this day*, library health (missing posters, missing files, untagged titles and more, each one click away from a fix) and quick links to Reports.
- **Scope tiles:** click **Films**, **Movies**, **Classic Porn** or **Scenes** at the top and the whole dashboard (charts, lists, tags, runtime, storage) recalculates for just that part of your library. The selected tile is highlighted; click it again, or **All**, to go back to everything.
- **Click to explore instead of jumping to a list:** clicking a decade bar, genre, country, director, studio or tag opens new charts right on the dashboard. A decade shows its years, a year shows its months (from release dates; year-only dates count as *unknown month*), and a genre or country shows its count over time plus its share of all films per decade. A director gets films per year, genre mix, most frequent cast and career span.
- **Keep drilling:** every bar, point and row inside a chart is clickable too, and filters combine (e.g. *Movies › Thriller › 1984 › Japan*). A breadcrumb shows where you are, and the browser Back button works.
- **Bar or Line, Decades or Years:** switch time charts with one click. Hover any bar or point for exact numbers.
- **Show these titles (N):** every view has a button that opens exactly those titles in the normal library list, with the same count.
- Text and charts only; the dashboard never shows posters. In cast lists for adult titles, only performers with a known birth date who were 18 or older at release are counted.

### 📈 Reports and *Ask a question*
- **Reports** (new button in the toolbar): ready-made, read-only reports such as films by country, top directors by tag, tags over decades, primary genres, studios and performers. Columns sort with a click, and you can open the titles behind any row.
- **Ask a question:** type something like *"Which director made the most westerns in the 1960s?"* The AI you set up writes one read-only query, Film Tagger checks it and runs it read-only (it can never change your library), and you get a short answer plus the table (and the query, if you want to see it). If it can't write a working query, you get the closest ready-made report instead.
- **Tag synonyms:** group tags that mean the same thing so reports count them together.

### 📅 Release dates
- **Release Date replaces Year** in the Edit window. The year follows the date automatically. TMDB fills in the full date, and TMDB's 1 January placeholder dates are stored as the year only.
- **Sort by release date:** a year-only date sorts as 1 July and a year-month date as the 15th, so they land in a sensible place among full dates.

### 👤 People and windows
- **Crop photo:** frame a person's photo in a 2:3 portrait box (drag and zoom). The full original is kept, so **Reset crop** always works.
- **Library & Settings and Reports windows** can be moved by their title bar and resized from any edge or corner. Film Tagger remembers where you left them; double-click the title bar to reset.
- **Toolbar:** Dashboard, Home, Library & Settings, Reports, About and Updates now sit on their own row with clean line icons.
- Film Tagger always starts with *Search in: Everything* and an empty search box.
- **Save & scan** button on the Scenes libraries card, and a new *Missing poster* filter.

### 🧠 Setting up a local AI with Ollama (optional, free, private)
*Ask a question* and Smart tagging work with any OpenAI-compatible service. To keep everything on your own computer, use [Ollama](https://ollama.com):
1. Install Ollama, then download a model, for example `ollama pull qwen2.5-coder:7b`. Models that are good at code write better queries.
2. In Film Tagger open **Library & Settings → Tags & Categories → Smart tagging with your own AI**. Set the address to `http://localhost:11434/v1`, type the model name (e.g. `qwen2.5-coder:7b`) and leave the key blank.
3. Open **Reports → Ask a question** and type your question.

With a local model, nothing leaves your computer. With an online service, the question and a description of your database's columns are sent so the AI can write the query, and the first rows of the result are sent so it can write the one-line answer.

## What's new in v1.2.16
Covers everything since v1.2.3 (versions 1.2.4 to 1.2.15 were not published separately).

### ⚙ New Library & Settings window
- **Windows-style layout:** a sidebar of categories, breadcrumbs, and a search box that finds any setting. Each category (Library folders, Connections, Tags & Categories, background jobs and more) has its own page.
- **Quit button** in the main header and in the settings header closes Film Tagger completely.
- The settings header shows the real Film Tagger icon.

### 📁 Scanning and scene folders
- **Scene folders are scanned completely,** including every studio subfolder, and are scanned first so a large film library cannot hide them. They no longer have to be listed under Library folders too.
- **A scene folder is never treated as a film library,** so its files are not sent to TMDB. Files already imported from a scene folder become scenes.
- **Browse…** buttons open the normal Windows folder chooser for film and scene folders.
- Scans save progress as they go, show the folder being read, and report per folder how many videos were found, which folders could not be opened, and how many files were skipped because you removed them earlier.

### 🎭 Matching and editing
- **ThePornDB lookups show progress** in the bar at the top and can be cancelled.
- **Primary genre:** type any genre, or pick from a list built from your Genre tags, genres TMDB saved on your films, genres you used before, and the standard TMDB genres.
- Updates to the app show straight away without a hard refresh.

## What's new in v1.2.3
### 🖼 Photo galleries
- **Shoot subfolders:** galleries that keep photos in subfolders one level down (one folder per shoot) now show all of them. The viewer groups them under a heading for each subfolder, after the top-level photos.
- **Zoom and pan in the photo viewer:** zoom with the mouse wheel toward the cursor, the + / − / 0 keys, double-click, or pinch on a touch screen, and drag to move around a zoomed photo. On-screen − % + Fit controls are included.
- **Type a zoom level:** click the zoom percentage, type a number such as 125 and press Enter. Esc or an invalid value puts it back.
- **Much faster thumbnails:** gallery thumbnails load roughly 10 times faster.

### 🔁 Matching and scanning
- **Loading a ThePornDB id now wins over hand edits:** when you enter a ThePornDB id and click Load, its details replace fields you had locked by editing them by hand (except changes made in the same edit window and a hand-edited poster). Background matching and Load with a blank id still protect your edits.
- **Renamed or moved files are found again:** if you rename or move a file outside the app, the next scan links it back to its existing item (same size and fingerprint), instead of treating it as removed and new. Relinks are logged to _filmtagger_relinks.csv. The first scan after updating may be slower once while fingerprints are stored.
- **Find Gallery Cancel really stops:** Cancel now stops a gallery download within about 2 seconds. Finished photos are kept, half-downloaded ones are removed, and the status shows how many were kept.

## What's new in v1.2.2
### ✏ Automatic renaming only for sure matches
- **ThePornDB scans now rename files only when the match is certain:** a fingerprint (file hash) match, or the studio, date, full title and every performer all agree with the file name, with no other scene scoring close. Every other match still gets its details, but the file keeps its name until you say so.
- **⚑ Soft match flag:** matched scenes whose file has not been renamed yet show a small orange flag in the bottom-right corner of their card. *Show only → Soft matches* lists just those. The flag goes away once the file is renamed or the scene is loaded again.
- **Rename waiting:** in *Library & Settings*, **Rename waiting…** opens a wide panel listing every waiting scene, older matched ones too, with its thumbnail, details, the current name and the new one. Tick the ones you want and click **Rename selected**, or use the **Rename** button on a single row. It shows 50 at a time, with *Show more*. Nothing is renamed until you click. Scenes marked *Review by hand* or *[Hold rename]* are never listed.

### 🗑 Removing and deleting
- **Remove from library** (the old *Delete*) takes an item out of the catalogue and leaves its files alone.
- **Delete files & remove from library** lists the exact files first, can include the photo gallery folder, and warns that it **can't be undone**. Files are deleted permanently, not sent to the Recycle Bin.
- **⬆ Upgrade file** (film page) replaces one of an item's video files with a better copy, e.g. 1080p for 720p. Pick the file to replace (if there are several) and the new file (Browse… or paste the path). Film Tagger always moves the new file into the old file's folder and names it after the film (for example `Doriana Grey (1976).mkv`). If an identical copy is already in that folder, that copy is used and the extra source is deleted; if a different file already has the intended name, the new one is saved as `(2)`. A compare step shows resolution, size and duration of both (ffprobe when installed) and the exact destination path. Cross-drive copies show progress, verify the size, then remove the source; a failed copy is cleaned up and leaves the old file alone. The item keeps its id, tags, cast, poster, hand edits and watched status; resolution, size, fingerprint and file-derived runtime follow the new file. The old file is **permanently deleted** after the new file is in place (this cannot be undone). Removed items entries matching the new file are forgotten, and subtitle or NFO files named after the old file are renamed only if you say so.
- **✏ Rename file & folder** (film page) renames this item's folder, video file(s), same-name sidecars (`.srt`, `.nfo`, …) and a matching stills/gallery folder to the standard name: `Title (Year)` for movies, the usual scene name for scenes. A confirm step lists the old and new names. If the new name is already taken, nothing is changed.
- **Restoring a removed item** now brings it back even if its file was moved or renamed in the meantime.

### 📏 Height
- Heights are always shown as feet and inches with centimetres in parentheses, e.g. **5′4″ (162 cm)** or **6′1″ (185 cm)**, everywhere a height appears (person page, edit profile). Inches are rounded to the nearest whole inch. Stored values stay in centimetres; a height typed in feet and inches is converted to cm when saved.

### Other
- New tests for automatic renaming, soft matches, deleting files and restoring removed items.

## What's new in v1.2.1
### ✂ Poster editor
- **Edit any poster in place:** open a film or scene (Movies, Classic Porn, Porn Scenes) and click **✂ Edit poster** under the poster.
- **Crop** with a draggable, resizable box, **locked to 2:3** by default (untick *Lock 2:3* for a free crop, or pick *Whole image*). **Rotate** 90° left or right and **flip** left-right.
- **Live size readout** of the result in pixels of the full-size original, with a **warning when it is under 600 px wide**.
- **High-quality save:** the edit is redone on the full-resolution original (JPEG quality 95, PNG stays PNG); only results over 2000 px on the long side are shrunk.
- The result is a **hand-edited custom poster**, so TMDB/ThePornDB fetches never replace it. The previous poster is kept in `posters/backup/`, and **↶ Restore previous** puts it back. *Cancel* changes nothing.

## What's new in v1.2.0
Better posters for Movies, a Find Gallery that learns from you, and gallery downloads that cope with the real world.

### 🖼 Find Posters
- **Browse every TMDB poster** for a Movies or Classic Porn film: open the film and click **🖼 Find Posters**. English and no-language posters come first, then the best-rated, with language, size and votes under each one. It uses the film's existing TMDB id, so there is no searching and only one TMDB request.
- **Click a poster to use it.** The full-size image is downloaded and saved as a **hand edit**, so later TMDB fetches never replace it.
- **↶ Restore previous poster** puts back what the film had before your last pick. Nothing is deleted: replaced posters are kept in `posters/backup/`.

<p align="center"><img src="docs/screenshots/18-find-posters.png" alt="Find Posters showing every TMDB poster for The Lady Eve (1941)" width="900"></p>

### 🧠 Find Gallery learns from the threads you paste
- When you **paste a ViperGirls thread URL** and click **Download**, Film Tagger reads that thread once and learns how ViperGirls posts the studio: the **prefix** it really uses, and whether its **thread titles leave performer names out**.
- Later searches for that studio try the learned prefix first (then the usual one), and for studios whose titles skip names they move straight to **prefix + last names** and aliases. The search panel shows the rule it used.
- Rules are learned **only from links you paste by hand**, never from automatic results, and a newer link replaces the old rule. View and delete them in **Library & Settings → Learned ViperGirls rules**.

### ⬇️ Gallery downloads that survive hiccups
- **Per-file hiccups no longer stop a download:** a photo that vanishes or is renamed while the folder is being checked is skipped, and gallery-dl is never left running on its own after an error.
- **Long folder names are shortened safely:** when `<video name> - GALLERY` would get close to the Windows 260-character path limit, the gallery gets a shortened, stable name (`<start of name>~<short hash> - GALLERY`). Existing long-named galleries are still found and used.
- **Resume by re-pasting the thread:** paste the same link again and choose to download into the existing gallery. Photos you already have are kept and the missing ones are added.

### 📷 Huge photos as posters
**Use this image** (From Gallery) and **poster upload** now accept big camera photos up to 200 MB. Anything over 15 MB is saved as a **2000 px JPEG copy** (aspect ratio kept); the original file is never changed.

> The Find Posters screenshot comes from a demo instance with one mainstream film, *The Lady Eve* (1941), and its real TMDB posters.

## What's new in v1.1.2
- **Studio click fixed:** clicking a studio finds all its scenes, including names with apostrophes, spelling variants and scenes matched only by folder.
- **Removed stays removed after moves:** a removed scene is recognised by name + size even after its file moves to another folder or drive.
- **Better removed-items list:** sorted by studio, then first performer, then date, and showing studio and performers. Removing a scene now saves its studio, cast and date.
- **Scans fill a blank studio** from the folder the scene is in.
- **Sturdier gallery downloads:** downloads keep going past failed images, retry only the failed links, de-duplicate sets that were posted twice, show an accurate failed count and skip dead image hosts.
- **Real Porn Scenes screenshots** in the README, captured and censored by the author.

## What's new in v1.1.1
A reliability and polish release for Scenes libraries, focused on Find Gallery, gallery downloads and studios.

### 🔎 Find Gallery that never hangs
- **Hang fix:** every forum request has a timeout, the panel shows live progress (*Step 2 of 5: "Ava Stone" with prefix…*, with a seconds counter), a **Retry** button appears on any failure, and the whole search gives up cleanly after **3 minutes**.
- **Searches ViperGirls' *Adult Photo Sets* only** (and its sub-forums), never the whole site.
- **Smarter search order:** each performer **alone** first (thread titles often leave out co-stars), then their **aliases** (from your library or ThePornDB), then **performers + studio**, and finally a **last-name fallback** with the studio prefix, labelled *last-name match* and ranked below full-name hits.
- **Never searches by title**, and scenes without a ThePornDB match use only performer names you already know.

<p align="center"><img src="docs/screenshots/scenes-06-find-gallery.jpg" alt="Find Gallery results" width="900"></p>

### ⬇️ Gallery downloads that finish
- **gallery-dl runs as a separate process with a log file**, which fixes the freeze where a download stalled at 0 files.
- **Post links are normalised** to `threads/<id>?p=<post>`; if a reply post has no images, the **whole thread** is tried automatically.
- **Dead sets are detected** (only "image removed" placeholders) and stopped early; placeholder and tiny files are cleaned up.
- **Dead image hosts are skipped:** hosts that no longer resolve (DNS failure) are left out and the rest of the set is still downloaded, with a note naming the skipped hosts.
- When it finishes, the scene's 📷 badge and **From Gallery** poster picker update straight away.

<p align="center"><img src="docs/screenshots/scenes-07-gallery-downloading.jpg" alt="Gallery downloading" width="900"></p>

<p align="center"><img src="docs/screenshots/scenes-08-gallery-done.jpg" alt="Freshly downloaded gallery" width="900"></p>

### 🎯 ThePornDB Fetch on matched scenes shows choices
Clicking **Fetch from ThePornDB** on a scene that is already matched no longer silently re-applies the match. It shows the candidates with your **current match** marked at the top, so you can keep it or switch with **Use**.

<p align="center"><img src="docs/screenshots/scenes-05-tpdb-choices.jpg" alt="ThePornDB choices" width="900"></p>

### 🏷️ Related studios
In **Library & Settings → Related studios**, link a sub-label to its parent studio (e.g. *Northwind Classics* ⇐ *Northwind Pictures*). ThePornDB matching counts either as the same studio, a match never changes your studio to the other label, and nothing is renamed.

<p align="center"><img src="docs/screenshots/15-related-studios.png" alt="Related studios in Library & Settings " width="900"></p>

### 🎬 Porn Scenes library
- **Studio sort** groups by studio, then the **first performer**, then **newest first**.
- **Performer names on cards**, under the title.
- **Studio click fixed:** clicking a studio finds all its scenes even with apostrophes, spelling variants or scenes that only match by folder.

<p align="center"><img src="docs/screenshots/scenes-02-one-studio.jpg" alt="One studio (scenes sorted by performer)" width="900"></p>

### 💽 Multiple scene roots, one library
- Scene folders on several drives (e.g. `D:\Porn Scenes` and `L:\Porn Scenes`) are shown as **one library**, with studio sub-folders merged.
- **Cross-drive move guard:** renames never move a file to another drive.
- **Removed stays removed after a move:** a removed scene is recognised by name + size even after it moves to another folder or drive.
- **Scans fill a blank studio from the folder** the scene sits in.

<p align="center"><img src="docs/screenshots/16-multi-root-library.png" alt="Library picker showing multiple scene roots as one library " width="900"></p>

> The Porn Scenes screenshots were captured and censored by the author from his own library. The settings and library-picker screenshots come from a demo instance with network access off.

## At a glance
| | |
|---|---|
| 📊 **Dashboard** | Library overview with scope tiles and click-to-explore bar and line charts; *Show these titles* opens any slice as a list |
| 📈 **Reports** | Read-only reports and *Ask a question* in plain English (local Ollama or any OpenAI-compatible AI) |
| 📚 **Catalogue** | Recursive scans of any folders or drives, posters, rich metadata, grid and table views, fast with 10,000+ items |
| 🏷️ **Tags** | Unlimited tags in your own categories, ALL / ANY / NOT search, primary genres, saved searches |
| 🎞️ **Scenes** | ThePornDB matching, standard file names, Fix all, studio and performer aliases, related studios |
| 📷 **Galleries** | `<video> - GALLERY` folders, From Gallery posters, Find Gallery search and gallery-dl downloads |
| 🧠 **AI** | Optional smart tagging and questions with any chatbot (no key), local Ollama / LM Studio, or any OpenAI-compatible API |
| 🖼️ **Smart crop** | On-device face detection centres 2:3 posters on the people |
| ⭐ **Scores & years** | Metacritic Metascore and User score on Movies, release years checked against IMDb, an IMDb id on every film |
| 🎨 **Photo editing** | Contrast, brightness, gamma and sharpen for gallery photos, with the original always kept |
| 🔒 **Private** | One local SQLite file, localhost only, no account or telemetry |

## Quick start
1. Install (Windows: run `FilmTaggerSetup.exe`; see [Install](#install)) and open http://localhost:5050.
2. **Library & Settings → Library folders:** add your film folders and click *Save & scan*.
3. Optional: add a free **TMDB key** for film posters and metadata, and a **ThePornDB token** plus **Scenes libraries** for adult scenes.
4. Tag away: open any title, add tags, or queue titles for **Smart tagging**.
5. For scenes: **Fetch from ThePornDB**, then **🔎 Find Gallery** to find and download a photo set into the scene's gallery folder.

## Feature guide
### Dashboard
- Click **Dashboard** (first button in the toolbar) for an overview of the library: totals, titles by decade, top genres, countries and directors, recently added, *On this day*, library health and links to Reports. Numbers are at most a minute old; click **Refresh** to recount now.
- **Scope tiles:** **Films**, **Movies** (your library folder named *Movies*), **Classic Porn** and **Scenes** focus the whole dashboard on that part of the library. Click the tile again, or **All**, to see everything. Library health always covers the whole library.
- **Explore:** click any bar, genre, country, director, studio or tag to open charts for it in place: decade → years → months, genre or country over time with its share of all films, director career span and films per year, genre mix, top tags and most frequent cast. Everything inside is clickable, and filters combine. Use the breadcrumb, **Back to Dashboard** or the browser's Back button to go back.
- **Show these titles (N)** opens the same titles in the library list. The count always matches, because the dashboard uses the same filters as the list.

### Reports
- **Reports** (toolbar) has ready-made, read-only reports: films by country, top directors by tag, tags over decades, primary genres, studios and performers. Click column headers to sort, and open the titles behind any row. Tag synonyms let several tags count as one.
- **Ask a question** in plain English. The AI you set up for Smart tagging writes one read-only query; Film Tagger checks it, runs it read-only and shows a short answer with the table. See [Setting up a local AI with Ollama](#-setting-up-a-local-ai-with-ollama-optional-free-private).
- Performer reports and answers only include people with a known birth date and only count titles released when they were 18 or older.

### Library
- **Library scan:** recursively finds video files (mkv, mp4, avi, mov, wmv, m4v, mpg, ts, webm, vob, …) in any folders or drives and guesses the title and year from file or folder names. Rescans add new files and flag missing ones. Film libraries are **read-only**: those files are never moved, renamed or deleted. (Scenes libraries can rename files; see below.)
- **Removed items stay removed:** removing a film or scene from the library remembers it, so rescans skip it even if the file is later renamed or moved. *Show removed items* in Library & Settings lists them and can bring them back. The files themselves are never touched.
- **Rich records:** title, original and alternative titles, release date (full date, year-month or year only; the year follows it), country, director, cast, studio, runtime, plot, poster, MPAA rating, resolution, subtitles, your 1–10 rating, watched flag, notes, storage location and file paths. Everything is editable.
- **Poster grid and sortable table**, fast with 10,000+ items. Scene cards show a studio line (studio · date · runtime).
- **Back to top:** a floating ↑ button appears in the grid, on person profiles and in long dialogs once you scroll down.
- **About and Check for Updates:** *ⓘ About* in the toolbar shows the version, author, links and data credits. *⟳ Updates* checks GitHub for a newer release and shows its notes with a link to the release page; nothing is downloaded or installed automatically. A quiet check at startup puts a small dot on the button when an update is out.
- **Backup / restore** as JSON or CSV.

### Tags, genres and search
- **Unlimited tags** with user-editable categories (Genre, Content, Themes, Mood, Setting, Era…), autocomplete and bulk add/remove. **The category you choose when adding a tag wins:** tag names are unique, so picking a different category moves that tag (for every film that has it). AI and CSV imports never change a tag's category.
- **Primary genre:** one main genre per film. In the Edit window it is free entry: pick from the list or type a new genre, which is then remembered for the list and the sidebar filter. A value you set by hand is locked; TMDB, *Fill missing Primary Genres* and smart tagging never overwrite it. Films in a *Classic Porn* folder are only ever auto-filled with Hardcore or Softcore, but you can set any value by hand.
- **Powerful search:** tag logic (ALL / ANY / NOT), text search in any field (accent-insensitive, including alternative titles), filters for year, decade, country, studio, primary genre, rating, runtime, watched, MPAA, resolution, subtitles and library folder. Searches can be saved, and Back/Forward history works for every filter.
- **Country, studio and decade links** show every film from that country, studio or decade. *Fill missing countries / studios* backfill older records from TMDB; values you edit are never overwritten.
- **Resolution** is auto-detected from the video files (ffprobe if installed, otherwise a built-in reader, otherwise the filename). **Subtitles** are detected from sidecar files (.srt, .ass, …) and embedded streams, and can be edited by hand.
- **Runtime from the files:** an empty runtime is filled from the video's real duration (ffprobe if installed, otherwise the MP4/MKV/AVI header) after every scan. Runtimes you edit by hand are never overwritten.

### Scenes libraries and ThePornDB
Mark one or more folders as **Scenes libraries** (Library & Settings) for individual adult scenes instead of full-length films. Scenes never use TMDB; they are looked up on [ThePornDB](https://theporndb.net) and get Primary genre Hardcore.
- **Matching:** *Fetch* looks a scene up from its file name and applies confident matches automatically. **Find…** opens a candidate picker in the Edit window with the best matches (studio, date, runtime, performers and score) and a search box; **Use** applies one. A ThePornDB scene id or URL can also be pasted and loaded directly.
- **Review unmatched** lists every scene without a ThePornDB match with its top candidates, ready to pick.
- **Standard file names:** on *Use*, *Fetch*/*Load* and on **Save** (when studio, date, performers or title changed), the file and its same-name sidecars move to `<Studio>\<Studio> - YYYY-MM-DD - <Performers> - <Title>.<ext>`. Windows-illegal characters are removed, nothing is overwritten (` (2)` is appended), junk double extensions like `.mp4 - EPORN.mp4` are cleaned, the catalogue path is updated, an emptied old studio folder is removed (never `_No Studio`) and every move is logged to `_filmtagger_renames.csv` in the scenes folder. Scenes missing studio, date or title are left alone with a note.
- **Fix all file names** (Library & Settings) shows every planned rename (current → new) with a count first, then applies them with the same rules. Scenes with **`[Hold rename]`** in their notes are skipped (useful for shaky matches); remove the marker to include them again.

### Scene photo galleries and Find Gallery
- **Galleries:** a folder named `<video stem> - GALLERY` beside a scene's video is its photo gallery. Scenes with one show a 📷 badge with the photo count; **📷 From Gallery** in the Edit window (films and scenes) uses any photo as the poster. *Fix all* moves the gallery with its video and scans never catalogue gallery photos as films.
- **Find Gallery** (🔎 in the Edit window) searches ViperGirls' *Adult Photo Sets* as a guest (no login). Searches are throttled (one at a time, at least 20 s apart), cached, time-limited (3 minutes) and shown step by step. Results are text only, ranked by performers and studio found plus a small boost for a close release date. You can edit the query, untick the studio prefix or paste a thread or post link.
- **Downloads** run [gallery-dl](https://github.com/mikf/gallery-dl) into the gallery folder with a live file count and **Cancel**. Nothing downloads until you click **Download**; adding to an existing gallery asks first. Scenes marked *Review by hand* are blocked from searching and downloading.
- **Learned ViperGirls rules:** a thread link you paste teaches Find Gallery the studio's real prefix and whether its titles name performers; manage the rules in Library & Settings. Long gallery folder names are shortened safely, and re-pasting a thread resumes a download.

### Libraries on several drives
- Several Scenes library folders (e.g. on `D:` and `L:`) appear as one library in the picker and filters.
- Renames stay on the drive the file is on; removed scenes stay removed even after they move (matched by name + size); scans fill an empty studio from the folder name.

### Posters
- **🖼 Find Posters** lists every TMDB poster for a Movies or Classic Porn film; your pick is a protected hand edit, with **↶ Restore previous poster** to undo.
- **Custom posters** by upload, URL, drag and drop or **From Gallery**; photos over 15 MB are saved as a 2000 px copy.

### People
- **Person profiles** for every actor, director, writer, producer, cinematographer and composer: photo, dates, bio and full filmography. Mainstream people come from TMDB ("You have 23 of 87", *Only films I have*); adult performers from ThePornDB (aliases, measurements, career, links), with the TMDB filmography kept when one exists.
- **Complete scene lists:** a performer's ThePornDB scenes are loaded page by page in the background (with progress) and cached, so performers with thousands of scenes show the true total. All your own scenes for that person are listed first as **In library**, linked by name, ThePornDB alias or scene id; the rest show 200 at a time with *Load more*. Scenes have their own *Only scenes I have* toggle.
- **Re-link** a person to a different ThePornDB performer or TMDB person by id or URL, or go back to automatic matching.
- **+ Person** adds someone by hand (name, photo, bio, links), for people neither service knows.
- **Rename a person:** *Edit profile → Name (primary)* or *make primary* on an alias; the old name is kept as an alias and credits follow.
- **Performer galleries:** link a photo folder to a person for a Gallery grid and viewer on their profile; *Hide from gallery* hides a photo without touching the file, and **Edit** crops, rotates, flips, and adjusts contrast, brightness, gamma and sharpen (original kept in `_originals`).
- **Crop photo** frames a person's photo in a 2:3 portrait box (drag and zoom) without losing the original; **Reset crop** undoes it.

### Metadata and AI
- **Optional TMDB metadata:** with a free key it fetches posters, cast, plot, runtime, genres, studios and countries for one film or the whole library, and fills in MPAA ratings. Your own poster art (upload, drag-and-drop or URL) is never replaced.
- **Metacritic:** Metascore and User score for Movies, cached for 30 days, linked to the critic and user reviews; a slug field fixes a wrong match.
- **IMDb:** an IMDb id field on every film (hand-typed ids are locked), *Fill missing IMDb ids*, and *Check years against IMDb* with safe ±1 year fixes on a film's own IMDb id and a preview of every folder, video and subtitle rename.
- **TV movies and miniseries** are catalogued as films, with TMDB's TV data used when there's no movie match.
- **Smart tagging (AI):** queue films and let an AI suggest tags and a primary genre. Every suggestion waits for your approval. Two ways:
  - **No key needed:** copy the ready-made prompt into any AI chatbot and paste back its JSON reply.
  - **Bring your own key:** connect any OpenAI-compatible API (OpenAI, OpenRouter, xAI, or local Ollama / LM Studio) to process the smart-tag queue.
- **AZNude Status** per film (see below).

## Porn Scenes features
Screenshots captured and censored by the author from his own Porn Scenes library.

**Home screen**

![Home screen](docs/screenshots/scenes-01-home.jpg)

**One studio (scenes sorted by performer)**

![One studio (scenes sorted by performer)](docs/screenshots/scenes-02-one-studio.jpg)

**Smart crop (performer automatically centered)**

![Smart crop (performer automatically centered)](docs/screenshots/scenes-03-smart-crop.jpg)

**Scene edit window**

![Scene edit window](docs/screenshots/scenes-04-edit-window.jpg)

**ThePornDB choices**

![ThePornDB choices](docs/screenshots/scenes-05-tpdb-choices.jpg)

**Find Gallery results**

![Find Gallery results](docs/screenshots/scenes-06-find-gallery.jpg)

**Gallery downloading**

![Gallery downloading](docs/screenshots/scenes-07-gallery-downloading.jpg)

**Freshly downloaded gallery**

![Freshly downloaded gallery](docs/screenshots/scenes-08-gallery-done.jpg)

## Screenshots
New in v1.4.0, captured from the author's own Film Tagger, *Movies* library only (no adult titles). The photo-editing shots use public-domain NASA photos (Apollo 11, Apollo 8, Mars), with a haze added to show what the sliders do.

Metacritic scores and the IMDb id field (Alien, 1979):

![Metacritic scores and IMDb id](docs/screenshots/23-metacritic-imdb-id.png)

Check years against IMDb:

![Check years against IMDb](docs/screenshots/24-imdb-year-check.png)

A miniseries as a film, with the character on hover (Storm of the Century):

![Miniseries character hover](docs/screenshots/25-miniseries-character-hover.png)

Edit profile with the Name field:

![Rename a person](docs/screenshots/26-person-edit-name.png)

Gallery photo editing, and before / after:

![Edit photo](docs/screenshots/27-gallery-photo-edit.png)

![Before and after](docs/screenshots/28-gallery-before-after.png)

Dashboard (v1.3.0), from a demo library of made-up mainstream titles and names:

![Dashboard overview](docs/screenshots/19-dashboard.png)

Scoped to the Movies library: every chart and list recalculates:

![Dashboard scoped to Movies](docs/screenshots/20-dashboard-scope-movies.png)

Drill-down: one genre over time (line) and its share of all films per decade:

![Dashboard drill-down: a genre over time](docs/screenshots/21-dashboard-drill-genre.png)

Drill-down: one year by month, from release dates:

![Dashboard drill-down: a year by month](docs/screenshots/22-dashboard-drill-year.png)

The v1.2.0 Find Posters screenshot is in [What's new in v1.2.0](#whats-new-in-v120) and the v1.1.1 screenshots in [What's new in v1.1.1](#whats-new-in-v111) above.
Movie screenshots show real mainstream titles and their TMDB posters from the author's own Movies library, copied into a separate demo instance (no adult titles). The Porn Scenes screenshots were captured and censored by the author. The smart-crop screenshots (v1.0.43) use made-up titles and abstract artwork.

![Plain centre crop (top) vs Film Tagger smart crop (bottom)](docs/screenshots/0-smart-crop-before-after.png)

![Smart-cropped poster grid, sorted by Last edited](docs/screenshots/8-smart-crop-grid.png)

![Focus slider with live poster preview](docs/screenshots/9-focus-slider.png)

![Sort menu with Last edited](docs/screenshots/10-sort-last-edited.png)

Library grid:

![Library grid](docs/screenshots/1-grid.png)

Table view with tags, genre, studio, resolution and MPAA columns:

![Table view](docs/screenshots/2-table.png)

Edit window for a film:

![Edit window](docs/screenshots/4-edit-film.png)

AI tag review: suggestions wait for your approval:

![AI tag review](docs/screenshots/17-smart-tag-review.png)

Person profile (library-only mode, no TMDB key):

![Person profile](docs/screenshots/5-person.png)

Library & Settings:

![Library and Settings](docs/screenshots/6-library-settings.png)

Scenes libraries, ThePornDB token and Fix all scene file names:

![Scenes settings](docs/screenshots/7-settings-scenes.png)

## Install
- **Windows (recommended):** download **`FilmTaggerSetup.exe`** from the [latest release](https://github.com/kylerhudson1975/film-tagger/releases/latest) and run it. It installs per user into `%LOCALAPPDATA%\Film Tagger` with a bundled Python 3.12, so no admin rights are needed. It adds Start Menu and (optionally) Desktop and sign-in shortcuts and an entry in *Apps* for uninstalling. Your library (`films.db`, custom posters and person photos) lives in `%LOCALAPPDATA%\Film Tagger Data` (outside the install folder). See [INSTALL.txt](INSTALL.txt).
  - Silent install: `FilmTaggerSetup.exe /S [/D=C:\path] [/NODESKTOP] [/STARTUP] [/PORT=5051]`. Silent uninstall (keeps the library): `uninstall.exe /S`.
  - Build the installer yourself on Linux: `installer/build_installer.sh` (needs `makensis`, `pip`, `curl`, `unzip`) → `dist/FilmTaggerSetup.exe`.
- **Windows (manual):** install Python 3, unzip the source, double-click `Install Film Tagger.bat`.
- **Mac / Linux:** `python3 -m pip install -r requirements.txt`, then `python3 app.py`, then open http://localhost:5050.

### Updating
Run the newer `FilmTaggerSetup.exe` over the existing install (close Film Tagger first, or use *Stop Film Tagger*). Your library and settings are kept, and the database is upgraded automatically on first start. For a source install, replace the program files (not `films.db` or `posters/`) and restart. A copy of `films.db` before updating is a good habit.

### ThePornDB API token (for Scenes libraries)
1. Create a free account at [theporndb.net](https://theporndb.net).
2. Open your profile → **API tokens** and create a token.
3. In Film Tagger open **Library & Settings → Scenes libraries**, paste the token and click *Save scenes settings*. Leave the field blank later to keep the saved token, or enter `-` to remove it.

The token is stored only in your local database. Never share it or put it in a screenshot or issue.

### MKV titles with MKVToolNix (optional)
When a scene is hard matched on ThePornDB (matched and its file renamed to the standard name) and the file is an `.mkv`, Film Tagger also writes the container title shown by VLC and Explorer, `<Studio> - <Title> (YYYY-MM-DD)`, plus global tags `TITLE`, `DATE_RELEASED`, `ACTOR` (one per performer), `ARTIST` and `PRODUCTION_STUDIO`. It uses the values in your library, so a title you edited by hand is the one written. This is an in-place header edit with `mkvpropedit` (no re-encode) and the file's modified date is kept. Files that are open in another program, *Review by hand* scenes and titles you changed inside the file yourself are left alone, and a failure never undoes the match (it is shown as a note and logged to `mkv_titles.log` next to the database). **Library & Settings → Rename & Files → Fix MKV titles…** shows a dry-run count first, then updates already hard-matched scenes. Films (not scenes) are not changed.

Install [MKVToolNix](https://mkvtoolnix.download) to turn this on (Windows: `winget install --id MoritzBunkus.MKVToolNix -e`). Film Tagger finds `mkvpropedit` on the PATH or in `C:\Program Files\MKVToolNix\`; restart Film Tagger after installing. Without it the feature is simply off. MKVToolNix is not bundled.

### TMDB API key (optional)
Free from themoviedb.org → Settings → API. Paste it under **Library & Settings → TMDB**. Without a key the app works offline with what is in your library.

## Smart tagging from the command line
```
python smarttag.py export-queue queue.json     # films you queued, as JSON
python smarttag.py import-tags tags.json       # AI reply -> pending tags for review
```
Reply format: `[{"film_id": 12, "tags": [{"name": "heist", "category": "Themes"}]}]`. See [SMART_TAG_PROMPT.txt](SMART_TAG_PROMPT.txt) for the full prompt.
REST equivalents: `GET /api/queue/export`, `POST /api/queue/import`, `GET /api/pending`, `POST /api/pending/review`.

## Privacy
- Everything stays on your computer in one SQLite file (`films.db`, plus a `posters/` folder for custom art). There is no account, telemetry or cloud service.
- The app only listens on `localhost` and rejects requests from other websites.
- Network requests only happen when **you** use them:
  - TMDB lookups, if you add a TMDB key;
  - ThePornDB lookups for Scenes libraries and adult performers, if you add a ThePornDB token;
  - Metacritic, for Metascore and User score on films in your *Movies* library (title and year only);
  - IMDb's public dataset download (`datasets.imdbws.com`), about once a week, for the year check;
  - ViperGirls (guest search) and the image hosts of a set, only when you use Find Gallery or click Download;
  - your chosen AI provider, if you set one up. For Smart tagging only the film's title, year, director, file path, a short plot and its existing tags are sent. For *Ask a question*, the question, a description of the database columns and the first rows of the answer are sent. With a local model (Ollama, LM Studio) nothing leaves your computer.
- API keys are stored only in your local database.

## Tech
Python 3 + Flask + SQLite, with a single-page HTML/JS front end. There is no build step. Dependencies are in `requirements.txt` (ffprobe is used for resolution and subtitle detection if installed; MKVToolNix's mkvpropedit, if installed, writes MKV titles for hard-matched scenes and for regular movies as Title (Year)). Gallery photo editing uses [Pillow](https://python-pillow.org) (bundled with the Windows installer). Find Gallery runs [gallery-dl](https://github.com/mikf/gallery-dl) as a separate program; see [THIRD_PARTY.md](THIRD_PARTY.md).

## Release history
<details><summary>Older release notes (v1.0.43 to v1.1.0)</summary>

### New in v1.1.0
- **Scene photo galleries:** put a scene's photo set in a folder named `<video stem> - GALLERY` beside the video and Film Tagger links it to the scene. Scenes with a gallery show a 📷 badge with the photo count, and the Edit window's **📷 From Gallery** picker lets you use any photo as the poster. *Fix all* file names moves a gallery folder along with its video, and scans never catalogue gallery photos as films.
- **Gallery re-check:** opening a scene's Edit window looks for its gallery again, so a folder added or removed outside the app is picked up straight away.
- **🔎 Find Gallery:** searches ViperGirls as a guest (no login) by the scene's performers plus the studio's prefix tag, falling back to one performer at a time and then performers plus studio as plain text. Results are text only, ranked by how many performers and the studio appear plus a small boost for a close release date. The query is editable and you can paste a thread or post link. Searches are throttled (one at a time, at least 20 s apart) and cached. Nothing downloads until you click **Download**, which runs [gallery-dl](https://github.com/mikf/gallery-dl) into the scene's gallery folder with a file count and **Cancel**, removes placeholder/tiny files and asks before adding to an existing gallery. Scenes marked *Review by hand* are blocked from searching and downloading.
- **Remove from library** keeps your scroll position.

### New in v1.0.46
- **Studio aliases:** the same studio often turns up under different spellings (e.g. *angels.love* from ThePornDB and *Angels Love* from file names). Map any spelling to one main name; case, accents and punctuation are ignored. The alias stays hidden but still works: studio filters and searches for it find the main name, ThePornDB matching treats it as the same studio, and every write (ThePornDB fetch, manual and bulk edits, TMDB studio fill, scans) saves the main name, so a later fetch never undoes the merge.
- **Studio aliases in Library & Settings:** type the alias and the main name and click *Merge studio*. After a confirmation, existing scenes are updated. Each alias is listed with a *remove* link (scenes keep the main name).
- **Tidy folders with Fix all:** after a merge, the scene renamer's *Fix all* preview shows matched scenes moving from the old spelling's folder into the main studio folder (e.g. `angels.love\` to `Angels Love\`). Nothing moves until you apply it.

### New in v1.0.45
- **Performer aliases everywhere:** performers often work under different names at different studios. Cast, People and Everything searches now match any of a performer's aliases (from ThePornDB or added by you), and a person page includes scenes and films credited under every alias.
- **+ Alias:** add another name for a person straight from their page. Hand-added aliases are kept when the profile is refreshed.
- **Merge with undo:** found the same performer twice? *⇄ Merge…* folds one person into the other after a confirmation. The other name becomes an alias, cast credits keep working, your files and cast lists are not changed, and each merge can be undone from the person page.
- **Alias-aware ThePornDB matching:** a file name that credits a performer under an alias now counts as a performer match.

### New in v1.0.44
- **Much faster ThePornDB matching:** searches now run in parallel, so finding a scene takes seconds instead of close to a minute.
- **ThePornDB search box always visible** in the scene edit window, prefilled with the title: tweak it and press Enter.
- **Smarter default sort:** picking the Porn Scenes library sorts by Studio; other libraries sort by Title.
- **Cleaner titles:** double quotation marks (straight, curly and « ») are removed anywhere in a scene title; apostrophes are kept.

### ✨ New in v1.0.43: smart-crop posters
Most library apps squeeze a wide cover into a poster slot with a blind centre crop, so the people end up cut in half. Film Tagger looks at the picture first.
- **Smart-crop posters for Scenes:** Film Tagger takes the full-width studio cover, finds the faces with an on-device face detector (YuNet, MIT licence; falls back to a person detector, then to the most detailed area) and centres the 2:3 poster on the people. It runs in the background whenever a cover changes; on the author's own library it re-centred 545 posters automatically. Images are analysed in memory only, nothing leaves your computer.
- **Focus slider with live preview:** not happy with a crop? Drag the Left/Right slider in the edit window and the poster updates live, in the dialog and in the grid behind it. *Auto* re-detects, *Reset* centres, and your hand-set value is never overwritten.
- **Sort: Last edited:** jump straight back to whatever you touched most recently, whether that was a tag edit, a poster change or a metadata refresh.
- Scene titles wrapped in quotation marks are cleaned up automatically, and the smart-tag prompt no longer adds Cum/Semen to all-girl films.

<p align="center"><img src="docs/screenshots/0-smart-crop-before-after.png" alt="Plain centre crop vs Film Tagger smart crop" width="900"></p>

</details>

## License
[MIT](LICENSE) © 2026 Kyle R. Hudson & Grok Bot

AI upscaling (✨ Upscale in the image editor) uses [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) (realesrgan-ncnn-vulkan v0.2.5.0, © Xintao Wang, [BSD-3-Clause](https://github.com/xinntao/Real-ESRGAN/blob/master/LICENSE)). It is not bundled: on Windows, the first click on Upscale offers to download the official release (~45 MB, size and SHA256 checked) into the Film Tagger data folder (`tools\realesrgan`); it runs as a separate program on your GPU.

Third-party software: [gallery-dl](https://github.com/mikf/gallery-dl) © Mike Fährmann, [GPL-2.0](https://github.com/mikf/gallery-dl/blob/master/LICENSE), installed alongside the app and run as a separate program (never imported or linked). Details in [THIRD_PARTY.md](THIRD_PARTY.md).

## AZNude Status

Each film has an **AZNude Status**: Hardcore, Softcore, Not found, or Unchecked (blank). It is shown in the Edit
window under Primary genre (with the date checked and a link to the AZNude page if known) and can be set by hand;
a hand-set value is never overwritten by imports. It can be filtered in the sidebar and shown as an optional list
column. It **never** changes Primary genre or tags.

The **✨ AZNude Status** button (Edit window, or right-click a film) adds the film to a separate AZNude queue.
The check itself happens outside the app:

    python smarttag.py export-aznude-queue aznude_queue.json
    python smarttag.py import-aznude results.json

`results.json` is a list of `{"film_id": 12, "status": "Hardcore" | "Softcore" | "Not found" | null, "url": "...", "note": "..."}`.
Imported films are removed from the AZNude queue. API: `POST /api/films/<id>/aznude` with
`{"status", "url", "note", "manual": false, "force": false}`.
