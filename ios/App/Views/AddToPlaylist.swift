/// The playlists of a song, and a whole album into one playlist.
import HomejamCore
import SwiftUI

/// In which playlists a song is: every tap counts at once, without a save button.
struct PlaylistsOfTrack: View {
    let track: Track
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Loaded(path: "/api/playlists?scope=library", topics: ["playlists"]) { (lists: [Playlist]) in
                Loaded(path: "/api/tracks/\(track.id)/playlists", topics: ["playlists"]) { (members: [TrackPlaylist]) in
                    PlaylistChecks(track: track, lists: lists.filter(\.canAdd), members: members)
                }
            }
            .page()
            .navigationTitle("Add to playlist")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }.accessibilityIdentifier("playlists-done")
                }
            }
        }
        .toasts()
        .presentationDetents([.medium, .large])
    }
}

private struct PlaylistChecks: View {
    let track: Track
    let lists: [Playlist]
    let members: [TrackPlaylist]
    @Environment(Account.self) private var account
    /// What the user chose, the server may not have confirmed it yet.
    @State private var chosen: [Int: Bool] = [:]
    @State private var saving: Set<Int> = []
    /// The last changed one comes first in the library; here no row may move away under the finger.
    @State private var order: [Int]
    @State private var creates = false

    init(track: Track, lists: [Playlist], members: [TrackPlaylist]) {
        self.track = track
        self.lists = lists
        self.members = members
        _order = State(initialValue: lists.map(\.id))
    }

    private var sorted: [Playlist] {
        lists.filter { !order.contains($0.id) } + order.compactMap { id in lists.first { $0.id == id } }
    }

    var body: some View {
        List {
            Button { creates = true } label: {
                Label("New playlist", systemImage: "plus").style(.title).frame(minHeight: 48)
            }
            .plainRow()
            ForEach(sorted) { list in
                let member = members.first { $0.playlistId == list.id }
                let isOn = chosen[list.id] ?? (member != nil)
                let isLocked = isOn && member?.canRemove == false
                Button { set(list, !isOn) } label: {
                    ChosenPlaylistRow(list: list, isChosen: isOn, note: isLocked ? "Added by someone else" : nil)
                }
                .disabled(isLocked)
                .opacity(isLocked ? 0.6 : 1)
                .accessibilityAddTraits(isOn ? .isSelected : [])
                .accessibilityIdentifier("in-\(list.name)")
                .plainRow()
            }
        }
        .listStyle(.plain)
        .buttonStyle(.plain)
        .sheet(isPresented: $creates) {
            PlaylistForm { created in set(created, true) }
        }
    }

    private func set(_ list: Playlist, _ on: Bool) {
        // Two changes of the same playlist at once could arrive in the wrong order.
        guard saving.insert(list.id).inserted else { return }
        let before = chosen[list.id]
        chosen[list.id] = on
        account.attempt {
            if on {
                try await account.changes.add(track, to: list.id)
                account.sync.acceptSuggestion(track.id, to: PlayerContext(type: "playlist", id: list.id))
            } else {
                try await account.changes.remove(track.id, from: list.id)
            }
            saving.remove(list.id)
            account.live.bump(["playlists"])
        } undo: {
            saving.remove(list.id)
            chosen[list.id] = before
        }
    }
}

/// All songs of an album into one playlist: one tap on it.
struct AddToPlaylist: View {
    let tracks: [Track]
    @Environment(Account.self) private var account
    @Environment(\.dismiss) private var dismiss
    @Environment(\.palette) private var palette
    @State private var creates = false

    var body: some View {
        NavigationStack {
            Loaded(path: "/api/playlists?scope=library", topics: ["playlists"]) { (lists: [Playlist]) in
                List {
                    Button { creates = true } label: {
                        Label("New playlist", systemImage: "plus").style(.title).frame(minHeight: 48)
                    }
                    .plainRow()
                    ForEach(lists.filter(\.canAdd)) { list in
                        Button { add(to: list) } label: { PlaylistRow(list: list) }.plainRow()
                    }
                }
                .listStyle(.plain)
            }
            .buttonStyle(.plain)
            .page()
            .navigationTitle("Add to playlist")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel", role: .cancel) { dismiss() } } }
        }
        .presentationDetents([.medium, .large])
        .sheet(isPresented: $creates) {
            PlaylistForm { created in add(to: created) }
        }
    }

    private func add(to list: Playlist) {
        dismiss()
        Task {
            do {
                // A single one can also wait for a connection.
                let isNew = try await tracks.count == 1
                    ? account.changes.add(tracks[0], to: list.id) : account.changes.add(tracks, to: list.id)
                account.live.bump(["playlists"])
                for track in tracks { account.sync.acceptSuggestion(track.id, to: PlayerContext(type: "playlist", id: list.id)) }
                account.toast = Toast(
                    text: isNew
                        ? String(localized: "Added to “\(list.name)”")
                        : String(localized: "Already in “\(list.name)”"))
            } catch { account.toast = Toast(text: errorText(error)) }
        }
    }
}
