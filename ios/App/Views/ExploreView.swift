/// What is not in the library yet: songs and artists for today, new releases, moods and genres. A tap plays it, the plus
/// keeps it.
import HomejamCore
import SwiftUI

/// The languages of the server; it has the names of the moods from YouTube Music.
private var language: String { Locale.current.language.languageCode == .german ? "de" : "en" }

/// On the home page: the way to the explore page.
struct ExploreCard: View {
    let covers: [String]
    @Environment(\.palette) private var palette

    var body: some View {
        RouteButton(route: .explore) {
            HStack(spacing: 14) {
                Image(systemName: "safari").font(.system(size: 22, weight: .semibold))
                    .foregroundStyle(palette(.onAccent))
                    .frame(width: 46, height: 46)
                    .background(palette(.accent), in: .circle)
                VStack(alignment: .leading, spacing: 2) {
                    Text("Explore").style(.section)
                    Text("New songs every day, artists like yours, moods and genres").style(.second).opacity(0.85)
                }
                .multilineTextAlignment(.leading)
                Spacer(minLength: 0)
                if let cover = covers.first { ForeignCover(url: cover, radius: 16).frame(width: 64, height: 64) }
                Image(systemName: "chevron.right").foregroundStyle(palette(.muted))
            }
            .padding(16)
            .frame(maxWidth: .infinity, minHeight: 104)
            .background(palette.hero, in: .rect(cornerRadius: 24))
            .contentShape(.rect(cornerRadius: 24))
        }
        .padding(.horizontal, 16)
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("explore")
    }
}

struct ExploreView: View {
    @Environment(Account.self) private var account
    @Environment(\.palette) private var palette
    @State private var showsAll = false

    private static let songsShown = 10

    var body: some View {
        Loaded(path: "/api/explore", topics: ["library", "radio"]) { (today: Explore) in
            List {
                state(today)
                if !today.songs.isEmpty { songs(today.songs) }
                if !today.artists.isEmpty {
                    section("Artists to get to know").plainRow()
                    ScrollView(.horizontal) {
                        LazyHStack(alignment: .top, spacing: 20) {
                            ForEach(today.artists) { ArtistPanel(artist: $0) }
                        }
                    }
                    .scrollIndicators(.hidden)
                    .scrollClipDisabled()
                    .plainRow()
                }
                if !today.releases.isEmpty {
                    section("New releases").plainRow()
                    ScrollView(.horizontal) {
                        LazyHStack(alignment: .top, spacing: 14) {
                            ForEach(today.releases) { ReleaseTile(release: $0) }
                        }
                    }
                    .scrollIndicators(.hidden)
                    .scrollClipDisabled()
                    .plainRow()
                }
                Moods()
            }
            .listStyle(.plain)
            .task(id: today.loading) {
                // The server says when the page is there; in case that gets lost.
                while today.loading, (try? await Task.sleep(for: .seconds(5))) != nil { account.live.bump(["radio"]) }
            }
        }
        .buttonStyle(.plain)
        .page()
        .navigationTitle("Explore")
    }

    private func section(_ text: LocalizedStringKey) -> some View {
        Text(text).style(.section).padding(.top, 14).accessibilityAddTraits(.isHeader)
    }

    @ViewBuilder private func state(_ today: Explore) -> some View {
        if today.loading {
            HStack(spacing: 12) {
                ProgressView()
                Text("Looking for songs that go with yours …").foregroundStyle(palette(.muted))
            }
            .plainRow()
        } else if let problem = today.problem {
            Text(errorText(APIError(status: 503, code: problem))).style(.second).foregroundStyle(palette(.danger)).plainRow()
        } else if today.songs.isEmpty {
            Text("Listen to some music first. Then you find songs here that go with it.").foregroundStyle(palette(.muted)).plainRow()
        }
    }

    @ViewBuilder private func songs(_ songs: [YtMusicTrack]) -> some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 2) {
                Text("New for you").style(.section).accessibilityAddTraits(.isHeader)
                Text("Not in your library, others every day").style(.second).foregroundStyle(palette(.muted))
            }
            Spacer(minLength: 0)
            PlayListButton(songs: songs)
        }
        .plainRow()
        MusicList(songs: songs, shown: showsAll ? nil : Self.songsShown)
        if !showsAll && songs.count > Self.songsShown {
            Button("Show all \(songs.count)") { showsAll = true }.buttonStyle(QuietButtonStyle()).plainRow()
        }
    }
}

/// Rows of a list of YouTube Music. After a song the others play, also those that are not shown.
struct MusicList: View {
    let songs: [YtMusicTrack]
    var shown: Int?
    @Environment(Account.self) private var account

    var body: some View {
        ForEach(ListedSong.rows(songs.prefix(shown ?? songs.count))) { row in
            MusicTrackRow(song: row.song, onPlay: { account.playList(songs, from: row.index) }).plainRow()
        }
    }
}

/// A row knows whether it was imported, so another song at its place needs a row of its own.
private struct ListedSong: Identifiable {
    let id: String
    let index: Int
    let song: YtMusicTrack

    static func rows(_ songs: some Sequence<YtMusicTrack>) -> [ListedSong] {
        var seen: [String: Int] = [:]
        return songs.enumerated().map { index, song in
            let key = song.youtubeId ?? song.title
            seen[key, default: 0] += 1
            return ListedSong(id: "\(key) \(seen[key] ?? 0)", index: index, song: song)
        }
    }
}

/// Plays a list of YouTube Music from its beginning. A party has no such songs.
struct PlayListButton: View {
    let songs: [YtMusicTrack]
    @Environment(Account.self) private var account
    @Environment(\.palette) private var palette

    private var isLoading: Bool { account.instant.map { link in songs.contains { $0.link == link } } ?? false }

    var body: some View {
        if account.player.role != .party {
            Button { account.playList(songs) } label: {
                HStack(spacing: 8) {
                    if isLoading { ProgressView().tint(palette(.onAccent)) } else { Image(systemName: "play.fill") }
                    Text("Play")
                }
            }
            .buttonStyle(MainButtonStyle())
            .disabled(!songs.contains { $0.youtubeId != nil })
            .accessibilityIdentifier("play-list")
        }
    }
}

private struct ArtistPanel: View {
    let artist: NewArtist
    @Environment(Account.self) private var account
    @Environment(\.palette) private var palette

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            RouteButton(route: .musicArtist(artist.channelId)) {
                HStack(spacing: 12) {
                    ForeignCover(url: artist.thumbnailUrl, radius: 28).frame(width: 56, height: 56)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(verbatim: artist.name).style(.title)
                        Text("Like \(artist.similarTo)").style(.second).foregroundStyle(palette(.muted))
                    }
                    .lineLimit(1)
                    Spacer(minLength: 0)
                }
                .contentShape(.rect)
            }
            ForEach(ListedSong.rows(artist.songs)) { row in
                MusicTrackRow(song: row.song, onPlay: { account.playList(artist.songs, from: row.index) })
            }
        }
        .frame(width: 300)
    }
}

/// Opens the album; the button on the cover plays it.
private struct ReleaseTile: View {
    let release: NewRelease
    @Environment(Account.self) private var account
    @Environment(\.palette) private var palette

    var body: some View {
        let key = "release \(release.browseId)"
        RouteButton(route: .musicAlbum(release.browseId)) {
            Tile(title: release.title, second: ([kindName(release.kind)] + release.artists).joined(separator: " · ")) {
                ForeignCover(url: release.thumbnailUrl, radius: 16)
            }
        }
        .overlay(alignment: .topTrailing) {
            if account.player.role != .party {
                Button { account.playAlbum(release.browseId, key: key) } label: {
                    Group {
                        if account.instant == key { ProgressView().tint(palette(.onAccent)) } else { Image(systemName: "play.fill") }
                    }
                    .foregroundStyle(palette(.onAccent))
                    .frame(width: 44, height: 44)
                    .background(palette(.accent), in: .circle)
                }
                .accessibilityLabel("Play \(release.title)")
                .padding(8)
            }
        }
    }
}

/// Moods and genres; without an answer the rest of the page is there all the same.
private struct Moods: View {
    @Environment(Account.self) private var account
    @Environment(\.palette) private var palette
    @State private var groups: [MoodGroup]?
    @State private var error: String?

    private let columns = [GridItem(.flexible(), spacing: 8), GridItem(.flexible(), spacing: 8)]

    var body: some View {
        // This row is always there, because it holds the task.
        VStack(alignment: .leading, spacing: 20) {
            if let error { Text(error).style(.second).foregroundStyle(palette(.danger)) }
            ForEach(groups ?? [], id: \.title) { group in
                VStack(alignment: .leading, spacing: 10) {
                    Text(verbatim: group.title).style(.section).accessibilityAddTraits(.isHeader)
                    LazyVGrid(columns: columns, spacing: 8) {
                        ForEach(group.moods) { mood in
                            RouteButton(route: .mood(mood.id)) {
                                Text(verbatim: mood.title).style(.title).lineLimit(2).multilineTextAlignment(.leading)
                                    .padding(.horizontal, 14)
                                    .frame(maxWidth: .infinity, minHeight: 56, alignment: .leading)
                                    .background(palette(.raised), in: .rect(cornerRadius: 16))
                                    .contentShape(.rect)
                            }
                        }
                    }
                }
            }
        }
        .padding(.top, 14)
        .plainRow()
        .task(id: account.connectivity.online) {
            guard groups == nil else { return }
            do {
                groups = try await account.api.get("/api/explore/moods?language=\(language)")
                error = nil
            } catch is CancellationError {
            } catch { self.error = errorText(error) }
        }
    }
}

/// The mixes of YouTube Music for a mood or a genre.
struct MoodView: View {
    let id: String

    var body: some View {
        Loaded(path: "/api/explore/moods/\(escaped(id))?language=\(language)", topics: []) { (mood: MoodPage) in
            ScrollView {
                VStack(alignment: .leading, spacing: 28) {
                    ForEach(Array(mood.groups.enumerated()), id: \.offset) { _, group in
                        VStack(alignment: .leading, spacing: 12) {
                            Text(verbatim: group.title).style(.section).padding(.horizontal, 16).accessibilityAddTraits(.isHeader)
                            ScrollView(.horizontal) {
                                LazyHStack(alignment: .top, spacing: 14) {
                                    ForEach(group.mixes) { mix in
                                        RouteButton(route: .mix(mix.id)) {
                                            Tile(title: mix.title, second: "Mix") { ForeignCover(url: mix.thumbnailUrl, radius: 16) }
                                        }
                                    }
                                }
                                .padding(.horizontal, 16)
                            }
                            .scrollIndicators(.hidden)
                        }
                    }
                }
                .padding(.vertical, 8)
            }
            .navigationTitle(Text(verbatim: mood.title))
        }
        .buttonStyle(.plain)
        .page()
    }
}

/// About 50 songs to listen to, and to keep some of them.
struct MixView: View {
    let id: String
    @Environment(\.palette) private var palette

    var body: some View {
        Loaded(path: "/api/explore/mixes/\(escaped(id))?language=\(language)", topics: ["library"]) { (mix: Mix) in
            List {
                VStack(alignment: .leading, spacing: 14) {
                    HStack(alignment: .bottom, spacing: 16) {
                        ForeignCover(url: mix.thumbnailUrl, radius: 16).frame(width: 124, height: 124)
                        VStack(alignment: .leading, spacing: 4) {
                            Text(verbatim: "Mix · YouTube Music").style(.second)
                            Text(verbatim: mix.title).style(.section).lineLimit(3).accessibilityAddTraits(.isHeader)
                            Text("\(mix.songs.count) tracks").style(.second)
                        }
                    }
                    if let description = mix.description { Text(verbatim: description).style(.second).opacity(0.85) }
                    PlayListButton(songs: mix.songs)
                }
                .padding(16)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(palette.hero, in: .rect(cornerRadius: 24))
                .plainRow()
                Text("Tap a song to listen. Nothing is added to your library until you choose the plus.")
                    .style(.second).foregroundStyle(palette(.muted)).plainRow()
                MusicList(songs: mix.songs)
            }
            .listStyle(.plain)
        }
        .buttonStyle(.plain)
        .page()
        .navigationBarTitleDisplayMode(.inline)
    }
}
