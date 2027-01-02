import HomejamCore
import SwiftUI
import UniformTypeIdentifiers

/// Whether songs overlap, and for how long; also in a party.
struct CrossfadeSetting: View {
    let seconds: Int
    var note: LocalizedStringKey?
    let change: (Int) -> Void
    @Environment(\.palette) private var palette
    /// While the finger is on the slider.
    @State private var chosen: Double?

    var body: some View {
        Toggle(isOn: Binding { seconds > 0 } set: { change($0 ? 5 : 0) }) {
            VStack(alignment: .leading, spacing: 2) {
                Text("Crossfade songs").font(note == nil ? nil : TextStyle.title.font)
                if let note { Text(note).style(.second).foregroundStyle(palette(.muted)) }
            }
        }
        .accessibilityIdentifier("crossfade")
        if seconds > 0 {
            HStack(spacing: 12) {
                Slider(value: Binding { chosen ?? Double(seconds) } set: { chosen = $0 }, in: 1...12, step: 1) { editing in
                    guard !editing, let value = chosen else { return }
                    chosen = nil
                    change(Int(value))
                }
                .accessibilityLabel("Length of the crossfade")
                Text(verbatim: "\(Int(chosen ?? Double(seconds))) s").style(.second).monospacedDigit()
            }
        }
    }
}

/// The pages of the settings.
enum SettingsPart: Hashable { case appearance, playback, offline, privacy, account }

/// The way to every page, and what is needed most: the offline mode.
struct SettingsView: View {
    @Environment(Account.self) private var account
    @Environment(\.palette) private var palette

    var body: some View {
        Form {
            Section {
                NavigationLink(value: Route.settingsOf(.account)) {
                    HStack(spacing: 14) {
                        Text(verbatim: account.me.username.prefix(1).uppercased())
                            .style(.section)
                            .frame(width: 48, height: 48)
                            .background(palette.hero, in: .circle)
                            .accessibilityHidden(true)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(verbatim: account.me.username).style(.title)
                            Text(verbatim: account.server.host() ?? "").style(.second).foregroundStyle(palette(.muted))
                        }
                    }
                }
                .accessibilityIdentifier("settings-account")
            }
            .listRowBackground(palette(.raised))
            OfflineModeSection().listRowBackground(palette(.raised))
            Section {
                NavigationLink(value: Route.settingsOf(.appearance)) {
                    SettingsLabel(title: "Appearance", note: "Brightness and color", symbol: "paintpalette")
                }
                .accessibilityIdentifier("settings-appearance")
                NavigationLink(value: Route.settingsOf(.playback)) {
                    SettingsLabel(title: "Playback", note: "Volume, crossfade, Smart Shuffle, radios", symbol: "play")
                }
                .accessibilityIdentifier("settings-playback")
                NavigationLink(value: Route.settingsOf(.offline)) {
                    SettingsLabel(title: "Offline", note: "Downloads, Wi-Fi, storage location", symbol: "arrow.down.circle")
                }
                .accessibilityIdentifier("settings-offline")
                NavigationLink(value: Route.settingsOf(.privacy)) {
                    SettingsLabel(title: "Privacy", note: "Private songs, memory of the radio", symbol: "lock")
                }
                .accessibilityIdentifier("settings-privacy")
            }
            .listRowBackground(palette(.raised))
            Section {
                if account.me.role == "admin" {
                    Link(destination: account.server.appending(path: "admin")) {
                        SettingsLabel(
                            title: "Admin", note: "Users, music, downloads and backups, in the browser", symbol: "server.rack", leaves: true)
                    }
                    .accessibilityIdentifier("open-admin")
                }
                Link(destination: account.server) {
                    SettingsLabel(
                        title: "Open the web app", note: "For uploads, import and export, cutting songs and pairing speakers.", symbol: "globe",
                        leaves: true)
                }
            }
            .listRowBackground(palette(.raised))
            Section {
                Text(verbatim: "Homejam \(version)").style(.second).foregroundStyle(palette(.muted))
                    .listRowBackground(Color.clear)
            }
        }
        .page()
        .navigationTitle("Settings")
        .navigationBarTitleDisplayMode(.inline)
    }

    private var version: String {
        let info = Bundle.main.infoDictionary
        return "\(info?["CFBundleShortVersionString"] ?? "") (\(info?["CFBundleVersion"] ?? ""))"
    }
}

/// What a page of the settings is about.
private struct SettingsLabel: View {
    let title: LocalizedStringKey
    let note: LocalizedStringKey
    let symbol: String
    /// Out of the app, into the browser.
    var leaves = false
    @Environment(\.palette) private var palette

    var body: some View {
        HStack(spacing: 14) {
            Image(systemName: symbol)
                .foregroundStyle(palette(.accent))
                .frame(width: 36, height: 36)
                .background(palette(.hover), in: .rect(cornerRadius: 10))
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 2) {
                Text(title).style(.title).foregroundStyle(palette(.text))
                Text(note).style(.second).foregroundStyle(palette(.muted)).multilineTextAlignment(.leading)
            }
            if leaves {
                Spacer(minLength: 0)
                Image(systemName: "arrow.up.right").foregroundStyle(palette(.muted)).accessibilityHidden(true)
            }
        }
    }
}

struct SettingsPartView: View {
    let part: SettingsPart

    var body: some View {
        switch part {
        case .appearance: AppearanceSettings()
        case .playback: PlaybackSettings()
        case .offline: OfflineSettings()
        case .privacy: PrivacySettings()
        case .account: AccountSettings()
        }
    }
}

/// On the first page and with the downloads.
private struct OfflineModeSection: View {
    @Environment(Account.self) private var account
    @Environment(\.palette) private var palette
    @State private var asksParty = false

    var body: some View {
        Section {
            Toggle(
                "Offline mode",
                isOn: Binding { account.connectivity.offlineMode || account.goesOffline } set: { on in
                    if on && account.party.party != nil { asksParty = true } else { account.setOfflineMode(on) }
                }
            )
            .disabled(account.goesOffline)
            .accessibilityIdentifier("offline-mode")
            .confirmationDialog("Leave the party?", isPresented: $asksParty, titleVisibility: .visible) {
                Button("Leave and go offline", role: .destructive) { account.setOfflineMode(true) }
            } message: {
                Text("In offline mode this device cannot be part of a party.")
            }
        } footer: {
            Text("This device uses no internet and only plays what is downloaded on it. Other devices cannot control it meanwhile.")
                .foregroundStyle(palette(.muted))
        }
    }
}

private struct AppearanceSettings: View {
    @Environment(Account.self) private var account
    @Environment(\.palette) private var palette

    var body: some View {
        Form {
            Section("Brightness") {
                Picker("Brightness", selection: Binding { account.me.theme } set: { account.change(theme: $0) }) {
                    Text("Like the system").tag("system")
                    Text("Dark").tag("dark")
                    Text("Light").tag("light")
                }
                .pickerStyle(.inline)
                .labelsHidden()
            }
            .listRowBackground(palette(.raised))
            Section {
                Picker("Color", selection: Binding { account.me.color } set: { account.change(color: $0) }) {
                    Text("From the cover").tag("cover")
                    Text("Ocean").tag("ocean")
                    Text("Honey").tag("honey")
                    Text("Coral").tag("coral")
                    Text("Fir").tag("fir")
                    Text("Lilac").tag("lilac")
                    Text("Graphite").tag("graphite")
                }
                .pickerStyle(.inline)
                .labelsHidden()
            } header: {
                Text("Color")
            } footer: {
                Text("Brightness and color apply to all your devices.").foregroundStyle(palette(.muted))
            }
            .listRowBackground(palette(.raised))
        }
        .page()
        .navigationTitle("Appearance")
        .navigationBarTitleDisplayMode(.inline)
    }
}

private struct PlaybackSettings: View {
    @Environment(Account.self) private var account
    @Environment(\.palette) private var palette
    @State private var songNodes: [SongNode] = []

    var body: some View {
        Form {
            Section {
                Toggle(
                    "Same volume for all tracks",
                    isOn: Binding { account.me.normalizeVolume } set: { account.change(normalizeVolume: $0) })
            } footer: {
                Text("Loud tracks are turned down.").foregroundStyle(palette(.muted))
            }
            .listRowBackground(palette(.raised))
            Section {
                CrossfadeSetting(seconds: account.me.crossfadeS ?? 0) { account.change(crossfadeS: $0) }
                    .disabled(!account.connectivity.online)
            } footer: {
                Text("The end of a song and the beginning of the next one sound together.").foregroundStyle(palette(.muted))
            }
            .listRowBackground(palette(.raised))
            // Older servers do not know it.
            if let every = account.me.smartShuffleEvery {
                Section {
                    Stepper(value: Binding { every } set: { account.change(smartShuffleEvery: $0) }, in: 1...10) {
                        if every == 1 { Text("A suggestion after every song") } else { Text("A suggestion after \(every) songs") }
                    }
                    .disabled(!account.connectivity.online)
                    .accessibilityIdentifier("smart-shuffle-every")
                } header: {
                    Text("Smart Shuffle")
                } footer: {
                    Text("Press shuffle twice in a playlist or in your liked songs: songs of your library that go with it are mixed in. That needs songs whose sound has been analyzed.")
                        .foregroundStyle(palette(.muted))
                }
                .listRowBackground(palette(.raised))
            }
            Section {
                Toggle(
                    "Show radios among the playlists",
                    isOn: Binding { account.showsRadios } set: { account.change(showRadios: $0) }
                )
                .disabled(!account.connectivity.online)
                .accessibilityIdentifier("show-radios")
            } footer: {
                Text("Every radio you start stays there until you hide it, up to ten.").foregroundStyle(palette(.muted))
            }
            .listRowBackground(palette(.raised))
            songSource.listRowBackground(palette(.raised))
        }
        .page()
        .task(id: account.live.count(["me"])) { await loadSongNodes() }
        .navigationTitle("Playback")
        .navigationBarTitleDisplayMode(.inline)
    }

    /// From where the songs of this device come first. Nothing without a node that sends songs.
    @ViewBuilder private var songSource: some View {
        if !songNodes.isEmpty {
            // The node may have been removed meanwhile.
            let known = account.songSource == "server" || songNodes.contains { "\($0.id)" == account.songSource }
            Section {
                Picker(
                    "Songs come first from",
                    selection: Binding { known ? account.songSource : nil } set: { account.chooseSongSource($0) }
                ) {
                    Text("Automatic").tag(String?.none)
                    Text("Main server").tag(String?.some("server"))
                    ForEach(songNodes) { node in
                        Text(verbatim: node.ready ? node.name : String(localized: "\(node.name) (not reachable now)"))
                            .tag(String?.some("\(node.id)"))
                    }
                }
                .accessibilityIdentifier("song-source")
            } footer: {
                Text("Only on this device, from the next song on. When this source is gone, full or does not have a song, another one steps in. Private songs always come from the main server.")
                    .foregroundStyle(palette(.muted))
            }
        }
    }

    /// Older servers do not know it, and then there is nothing to choose.
    private func loadSongNodes() async {
        guard let nodes: [SongNode] = try? await account.api.get("/api/nodes/listening") else { return }
        songNodes = nodes
    }
}

private struct OfflineSettings: View {
    @Environment(Downloads.self) private var downloads
    @Environment(\.palette) private var palette
    @State private var asksClear = false
    @State private var picksFolder = false
    @State private var folderFailed = false

    var body: some View {
        Form {
            OfflineModeSection().listRowBackground(palette(.raised))
            wifiOnly.listRowBackground(palette(.raised))
            downloaded.listRowBackground(palette(.raised))
            storage.listRowBackground(palette(.raised))
        }
        .page()
        .navigationTitle("Offline")
        .navigationBarTitleDisplayMode(.inline)
        .fileImporter(isPresented: $picksFolder, allowedContentTypes: [.folder]) { result in
            if case .success(let url) = result { folderFailed = !downloads.use(folder: url) }
        }
        .confirmationDialog("Delete all downloads?", isPresented: $asksClear, titleVisibility: .visible) {
            Button("Delete all downloads", role: .destructive) { downloads.clear() }
        } message: {
            Text("The tracks are deleted from this device. They stay on the server.")
        }
    }

    private var wifiOnly: some View {
        Section {
            Toggle("Download only over Wi-Fi", isOn: Binding { downloads.wifiOnly } set: { downloads.setWifiOnly($0) })
                .accessibilityIdentifier("wifi-only")
        } footer: {
            Text("Saves your mobile data. Playing tracks that are not downloaded still uses it.").foregroundStyle(palette(.muted))
        }
    }

    private var lists: [OfflineSource] { downloads.plan.sources.filter { !$0.isSingle } }
    private var singles: [OfflineSource] { downloads.plan.sources.filter(\.isSingle) }

    private func remove(_ sources: [OfflineSource], _ offsets: IndexSet) {
        for source in offsets.map({ sources[$0] }) { downloads.set(source, on: false) }
    }

    private var downloaded: some View {
        Section("Downloads on this device") {
            if downloads.plan.sources.isEmpty {
                Text("Nothing downloaded. Use the arrow on a playlist, an album or your liked songs, or the menu of a track.")
                    .style(.second).foregroundStyle(palette(.muted))
            }
            ForEach(lists) { source in
                let progress = downloads.progress(source.id)
                LabeledContent {
                    Text(verbatim: "\(progress?.done ?? 0) / \(progress?.total ?? 0)").monospacedDigit()
                } label: {
                    source.id == OfflineSource.liked ? Text("Liked songs") : Text(verbatim: source.name)
                }
            }
            .onDelete { remove(lists, $0) }
            if !singles.isEmpty {
                DisclosureGroup {
                    ForEach(singles) { source in Text(verbatim: source.name) }
                        .onDelete { remove(singles, $0) }
                } label: {
                    LabeledContent("Single tracks", value: "\(singles.count)")
                }
            }
            if downloads.waitsForWifi && downloads.missing > 0 {
                Text("Waiting for Wi-Fi").style(.second).foregroundStyle(palette(.muted))
            }
            if !downloads.stored.isEmpty {
                LabeledContent("Used space", value: Int64(downloads.usedBytes).formatted(.byteCount(style: .file)))
            }
            if !downloads.plan.sources.isEmpty {
                Button("Delete all downloads", role: .destructive) { asksClear = true }
            }
        }
    }

    private var storage: some View {
        Section {
            if let folder = downloads.folder { Text(verbatim: folder) } else { Text("In the app") }
            if !downloads.reachable {
                Text("The folder cannot be reached. Connect the drive or choose another place.").style(.second).foregroundStyle(palette(.danger))
            }
            if folderFailed { Text("This folder cannot be used. Choose another one.").style(.second).foregroundStyle(palette(.danger)) }
            if downloads.moving {
                Text("Moving to the new storage location").style(.second).foregroundStyle(palette(.muted))
            }
            if downloads.full {
                Text("Not all songs fit into the new storage location. The others stay where they were.")
                    .style(.second).foregroundStyle(palette(.danger))
            }
            Button("Choose a folder") { picksFolder = true }
                .accessibilityIdentifier("choose-folder")
                .onAppear { downloads.lookAgain() }
            if downloads.folder != nil {
                Button("Use the storage of the app") { downloads.useApp() }
                if downloads.hasSongFiles {
                    Picker("File format", selection: Binding { downloads.format } set: { downloads.setFormat($0) }) {
                        Text(verbatim: "AAC (.m4a)").tag(SongFormat.aac)
                        Text("Best quality").tag(SongFormat.best)
                        Text(verbatim: "MP3, 320 kbit/s").tag(SongFormat.mp3)
                    }
                    .accessibilityIdentifier("download-format")
                    formatNote.style(.second).foregroundStyle(palette(.muted))
                }
            }
        } header: {
            Text("Storage location")
        } footer: {
            VStack(alignment: .leading, spacing: 8) {
                if downloads.folder != nil && downloads.hasSongFiles {
                    Text("A folder for each playlist and album, with files like “Artist - Title”. A song in two playlists is there twice. Homejam deletes what you no longer download, so do not keep files of your own in here.")
                } else {
                    Text("In a folder you choose, downloads get readable names and tags, for example for DJ software.")
                }
                Text("Your downloads move along when you change it. In iCloud Drive, iOS may remove songs from this device to save space.")
            }
            .foregroundStyle(palette(.muted))
        }
    }

    private var formatNote: Text {
        switch downloads.format {
        case .aac: Text("Small files without another conversion. Most players and DJ software read them.")
        case .best: Text("FLAC for songs the server has lossless, otherwise AAC. Large files, and the player has to read FLAC.")
        case .mp3: Text("Runs on nearly every device. The server converts every song, so it takes longer and loses a little quality.")
        }
    }
}

private struct PrivacySettings: View {
    @Environment(Account.self) private var account
    @Environment(\.palette) private var palette
    @State private var asksRadio = false

    var body: some View {
        Form {
            // Older servers do not know it.
            if let isPrivate = account.me.importPrivate {
                Section {
                    Toggle("Import songs privately", isOn: Binding { isPrivate } set: { account.change(importPrivate: $0) })
                        .disabled(!account.connectivity.online)
                        .accessibilityIdentifier("import-privately")
                } footer: {
                    Text("Only you see and hear private songs. This is the default for new imports, you can change it at every import.")
                        .foregroundStyle(palette(.muted))
                }
                .listRowBackground(palette(.raised))
            }
            Section {
                Button("Delete the memory of the radio", role: .destructive) { asksRadio = true }
                    .disabled(!account.connectivity.online)
                    .accessibilityIdentifier("forget-radio")
                    .confirmationDialog("Delete the memory of the radio?", isPresented: $asksRadio, titleVisibility: .visible) {
                        Button("Delete", role: .destructive) {
                            account.attempt(success: "The radio has forgotten everything.") {
                                try await account.api.run("DELETE", "/api/radio/feedback")
                                account.live.bump(["radio"])
                            }
                        }
                    } message: {
                        Text("Songs you heard or skipped lately can then come again. Songs you kept stay in the library.")
                    }
            } header: {
                Text("Memory of the radio")
            } footer: {
                Text("The server remembers which songs of the radio you heard, skipped or kept, so that they do not come again for two weeks. Nobody else can see that, not even admins.")
                    .foregroundStyle(palette(.muted))
            }
            .listRowBackground(palette(.raised))
        }
        .page()
        .navigationTitle("Privacy")
        .navigationBarTitleDisplayMode(.inline)
    }
}

private struct AccountSettings: View {
    @Environment(AppModel.self) private var app
    @Environment(Account.self) private var account
    @Environment(\.palette) private var palette
    @State private var asksLogout = false
    @State private var asksServer = false

    var body: some View {
        @Bindable var account = account
        Form {
            Section {
                LabeledContent("Username", value: account.me.username)
                LabeledContent("Server", value: account.server.host() ?? "")
                Button("Change server") { asksServer = true }
                    .disabled(account.connectivity.offlineMode)
                    .accessibilityIdentifier("change-server")
            }
            .listRowBackground(palette(.raised))
            Section {
                TextField("Name", text: $account.deviceName).onSubmit { account.deviceNameChanged() }
            } header: {
                Text("Name of this device")
            } footer: {
                Text("Your other devices show this name.").foregroundStyle(palette(.muted))
            }
            .listRowBackground(palette(.raised))
            Section {
                Button("Log out", role: .destructive) { asksLogout = true }
                    .disabled(account.connectivity.offlineMode)
                    .accessibilityIdentifier("logout")
            }
            .listRowBackground(palette(.raised))
        }
        .page()
        .navigationTitle("Account")
        .navigationBarTitleDisplayMode(.inline)
        .confirmationDialog("Log out?", isPresented: $asksLogout, titleVisibility: .visible) {
            Button("Log out", role: .destructive) { Task { await app.logout() } }
        } message: {
            Text("Downloads stay on this device.")
        }
        .confirmationDialog("Change server?", isPresented: $asksServer, titleVisibility: .visible) {
            Button("Change server") { app.changeServer() }
        } message: {
            Text("You are logged out and can enter another address. The downloads on this device are deleted once you log in to another server.")
        }
    }
}
