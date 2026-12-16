# Feature Specification: Installable App

**Feature Branch**: `009-installable-app`

**Created**: 2026-12-16

**Status**: Draft

**Input**: Phase 2 feature `installable-app` from docs/roadmap.md and decision D1:
- the site installs to a phone's home screen and opens full screen;
- the example routes work offline from the static files;
- a flight search result or booking confirmation can be shared from another app straight into the paste box;
- the custom domain and the Google Play package are prepared, for the owner to finish.

The owner asked on 2026-12-15 for Phase 2 to run unattended. Recommended decisions are adopted and logged in [specs/phase2-decisions.md](../phase2-decisions.md).

## Context

Travel Check is used on a phone, often at an airport or on a plane, where the connection is poor or missing. Today the site needs a connection for every visit, even for the 12 example routes whose files are static. To look up a booking, the visitor copies its text, opens the site, finds the paste box and pastes.

Two limits shape this feature:
- **Search needs the data service** (ADR-0017, decision D6). Offline, only the example routes can work.
- **Pasted text never leaves the browser** (decision D11). Text shared from another app holds the same personal data, so the same promise applies.

Three steps need the owner's accounts: DNS records for `barreras.codes`, the custom domain settings, and a Google Play developer account ($25). This feature prepares them.

## Clarifications

### Session 2026-12-16

The owner asked for recommended decisions to be adopted directly. Each is also in the decision log (D30 to D36).

- Q: What works offline? → A: Everything that uses the static files: the page, the 12 example routes with their comparison, details, timeline and map paths, "How the numbers work", and looking up flight numbers among the examples. The background map and search across all routes need a connection, and the page says so.
- Q: When is the offline copy made, and how big may it be? → A: On the first visit, after the page has loaded, in the background. At most 800 KB compressed. It is not made when the visitor's browser asks to save data.
- Q: When online, can a visitor see an old saved copy? → A: Only when the site does not answer within 4 seconds. Otherwise the page always comes from the site. A page and its data always come from the same build.
- Q: What happens to shared text? → A: It goes into the paste box and is looked up at once, exactly as if pasted. The text is handled on the device; only the flight numbers and the date are sent to the data service.
- Q: How does a visitor install? → A: Through the browser's own install control. Where the browser tells the page that it can be installed, the page also shows an "Install the app" button in the footer. It never shows a pop-up.
- Q: What is done about the domain and Google Play? → A: The site and the data service are made ready, so that the owner's steps need no code change. A guide gives every step in order. Nothing is moved or published by this feature.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Use the examples without a connection (Priority: P1)

A visitor who has opened Travel Check once opens it again on a plane. The page loads, says it is offline and what works, and shows the example routes in full.

**Why this priority**: it is what an installed app must do to be worth installing. Without it, the installed icon opens an error page.

**Independent Test**: open the built site, wait for the offline copy, cut the connection, reload, and check the landing figures, another example route, the map paths and a lookup of an example's flight numbers.

**Acceptance Scenarios**:

1. **Given** one earlier visit, **When** the site is opened without a connection, **Then** it shows the same example figures as online, with their samples and period, and a notice that it is offline and what works.
2. **Given** the offline page, **When** the visitor opens any other example route, **Then** it opens with its list, details, timeline and map paths.
3. **Given** the offline page, **When** the visitor looks up two flight numbers, **Then** the example routes are searched at once, and the page says that the full search needs a connection. It does not say that the data service is waking.
4. **Given** the offline page, **When** the visitor opens a route outside the examples, **Then** the page says at once that this route needs a connection, with a way to retry and to go back to the example.
5. **Given** the offline page, **When** the connection returns, **Then** the notice disappears.
6. **Given** a visitor online after a new version was published, **When** they open the site, **Then** they see the new version, not the saved one.
7. **Given** a first visit on which no copy has been saved, **When** the connection drops, **Then** the notice does not claim that the examples are saved.

### User Story 2 - Share a booking into the paste box (Priority: P2)

A visitor has Travel Check installed on an Android phone. In the airline's app or a mail app they share the text of a booking, and choose Travel Check. It opens with the text in the paste box and the result below.

**Why this priority**: it removes the copy, switch and paste steps in the place where the visitor already has the flight numbers. It needs the installed app, so it follows User Story 1.

**Independent Test**: send the share request that a phone would send to the built site, and check the paste box, the lookup and that no request carried the text.

**Acceptance Scenarios**:

1. **Given** the installed app, **When** text with two flight numbers and a date is shared to it, **Then** the app opens on "By flight numbers" with that text in the box and the result shown.
2. **Given** shared text with no flight number, **When** the app opens, **Then** the text is in the box and the page says that no flight number was found and which forms it reads.
3. **Given** any shared text, **When** it is handled, **Then** no request outside the device contains it, and the page's address does not contain it. Only the flight numbers and the date are sent.
4. **Given** a shared lookup, **When** the visitor reloads or goes back, **Then** the text is not stored any more, and the address opens the same lookup.
5. **Given** no connection, **When** text is shared, **Then** the app opens and searches the example routes, as in User Story 1.

### User Story 3 - Install the app (Priority: P3)

A visitor installs Travel Check from their browser. It gets its own icon and name, and opens in its own window without browser controls.

**Why this priority**: browsers offer installation once the first two stories' parts exist; this story adds the identity and a visible way to install.

**Independent Test**: read the built site's app description and check its name, icons, colors, start address and share entry; check that the install button appears only when the browser offers installation, and works with the keyboard.

**Acceptance Scenarios**:

1. **Given** a browser that supports installation, **When** the visitor opens the site, **Then** the browser's install control is offered.
2. **Given** the browser offers installation, **When** the visitor reads the footer, **Then** an "Install the app" button is there, and choosing it opens the browser's own question.
3. **Given** the app is already installed and open in its own window, or the browser does not offer installation, **When** the page is shown, **Then** there is no install button.
4. **Given** an iPhone, **When** the visitor adds the site to the home screen, **Then** it has the Travel Check icon and opens in its own window.

### User Story 4 - Ready for the domain and Google Play (Priority: P4)

The owner follows one guide to move the site to `travelcheck.barreras.codes` and later to publish it on Google Play, without changing code.

**Why this priority**: it depends on the owner's accounts and can happen at any time after the first three stories.

**Independent Test**: build the site with the domain's settings and check that it works at the root of a domain and serves the Google Play ownership file; build it without them and check that nothing changed.

**Acceptance Scenarios**:

1. **Given** the owner has set the domain, **When** the site is rebuilt, **Then** it works at the domain's root, with its checks.
2. **Given** the owner has the Play signing fingerprint, **When** they set it, **Then** the site serves the ownership file at `/.well-known/assetlinks.json`.
3. **Given** neither is set, **When** the site is built, **Then** it stays at its present address and serves no ownership file.
4. **Given** a page at the new domain, **When** it asks the data service, **Then** the service answers it.

### Edge Cases

- **A new version is published while a page is open:** the open page keeps its own saved files, so parts it loads later still match it.
- **The network answers but is useless** (a captive portal, or an airport network that hangs): after 4 seconds the saved copy is shown. A portal's own page is shown as it is.
- **The site itself fails** (a server error): the saved copy is shown.
- **A saved file is damaged or of another version:** the copy is checked when it is made. If any file does not match, none of the new copy is kept, and the earlier copy stays.
- **The browser removes the copy** (storage cleared, or not used for a long time): the site works as on a first visit.
- **A new version with new data was published, and the visitor then loses the connection:** the new page works offline too, although the earlier version's part is still running.
- **The browser asks to save data for a time:** an earlier copy stays in use, and the copy is saved on a later visit.
- **The browser cannot save a copy** (private window, old browser): the site works as today.
- **A share when the app's part on the device is missing** (a store app never opened before, or the browser's storage was cleared): the phone then sends the text to the site's host, which refuses it. The page cannot prevent this; the guide and the methodology say so. The next visit repairs it.
- **Shared text is very long:** the first 20,000 characters are used.
- **A share of only a link:** the link is put in the box and read like any other text.
- **The browser reports "online" wrongly:** the page behaves as today: it waits for the data service, then says that search is unavailable.

## Requirements *(mandatory)*

### Functional Requirements

**Offline**

- **FR-001**: After the first visit, the site MUST open without a connection and show every example route, its details, comparison, timeline and map paths, "How the numbers work", and lookups among the examples.
- **FR-002**: Every figure shown offline MUST be the same as online for that build, with the same definition, sample, period and build date. A route whose saved list can be shorter than online MUST say so.
- **FR-003**: A page MUST never be combined with data files of another build. Every file of the offline copy MUST be verified against the build when it is saved.
- **FR-004**: Online, the page MUST come from the site. The saved copy is used only when the site cannot be reached, answers with a server error, or does not answer within 4 seconds.
- **FR-005**: The offline copy MUST be made after the page has loaded, MUST be at most 800 KB compressed, and MUST NOT be made when the browser asks to save data.
- **FR-006**: Without a connection, the page MUST show a notice that it is offline and that search and other routes need a connection. It says that the example routes work only when the copy is saved. The notice is announced to screen readers and disappears when the connection returns.
- **FR-007**: Without a connection, search and routes outside the examples MUST answer at once, without the "waking" message: the examples are searched, or the page says that a connection is needed, with Retry.
- **FR-008**: Requests to the data service and the map's background MUST NOT be stored or changed by the offline part.

**Share**

- **FR-009**: The installed app MUST accept shared text and links. It opens on "By flight numbers" with the text in the box and the lookup done, exactly as if the text had been pasted.
- **FR-010**: Shared text MUST be handled on the device. It MUST NOT be in any request or in the page's address, and MUST be deleted when the page has read it.
- **FR-011**: Files (for example a PDF or a picture of a booking) MUST NOT be offered as shareable.

**Install**

- **FR-012**: The site MUST describe itself as an app: name, short name, description, icons for Android, iPhone and desktop (including one that stays whole when the system cuts it to a circle), colors, start address and own-window display.
- **FR-013**: An "Install the app" button MUST be in the footer only while the browser offers installation. It is a normal button with a text label. There is no pop-up or banner.

**Domain and Google Play**

- **FR-014**: One setting MUST move the build from its present address to the root of a domain. Without it, the build is unchanged.
- **FR-015**: One setting MUST make the build serve the Google Play ownership file. Without it, the file does not exist.
- **FR-016**: The data service MUST answer pages at `https://travelcheck.barreras.codes`.
- **FR-017**: A guide MUST list the owner's steps for the domain, the data service's address and Google Play, in order, with exact values, how to check each step and how to undo it.

**Quality**

- **FR-018**: The existing budgets for speed, size and accessibility MUST hold. The offline notice and the install button MUST work with the keyboard and at 320 px width.
- **FR-019**: A single documented change MUST be able to remove the offline copy from every visitor's browser, and shared text MUST still stay on the device.

### Key Entities

- **App description**: the name, icons, colors, addresses and share entry that a browser reads to install the site.
- **Offline copy**: the files of one build saved on the device, each with its checksum. It belongs to exactly one build.
- **Shared text**: the text from another app, kept on the device only until the page reads it.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: With the connection cut after one visit, all 12 example routes open with the same figures as online, in under 1 second each.
- **SC-002**: The offline copy is at most 800 KB compressed, and the first view's budgets (150 KB scripts, 150 KB data, Lighthouse performance 90 or more, accessibility 100) still hold.
- **SC-003**: Offline, a lookup or a route outside the examples gives its answer in under 1 second, instead of after 90 seconds.
- **SC-004**: For every text in the paste box's test set, sharing it gives the same flights, date and messages as pasting it, and no request contains the text.
- **SC-005**: Browsers' installability requirements are met at the present address and at the root of a domain.
- **SC-006**: Automated accessibility checks find no problem in the offline and install states at 320 px and 1280 px.

## Assumptions

- Android, Windows, macOS and ChromeOS browsers based on Chromium support installation and sharing to the app. iPhone and iPad support adding to the home screen and offline use, but not sharing to a web app.
- The present address stays until the owner moves it. Apps installed from the old address do not move with the site, so the guide recommends moving before promoting installation.

## Out of Scope

- Moving the domain, opening the Google Play account and publishing: the owner's accounts.
- The Apple App Store (Phase 5) and the Microsoft Store.
- Offline search across all routes, saving searched routes for offline use, and an offline background map.
- Notifications, background updates and syncing.
- Reading files or pictures of bookings.
