/// What downloads are called in a folder of the user, so that they are found without this app: a folder for each list, and in it
/// "Artist - Title". The same as `frontend/src/offline/names.ts`, see `shared/download-names.json`.
import Foundation

/// The format of the downloads in a folder of the user. `best` is FLAC for the songs that have it.
public enum SongFormat: String, CaseIterable, Codable, Sendable {
    case aac, best, mp3
}

public enum DownloadNames {
    /// File systems allow 255 bytes, and there are endings and numbers.
    private static let maxBytes = 180
    /// Windows cannot open these, also with an ending.
    private static let reserved = Set(["con", "prn", "aux", "nul"] + (0...9).flatMap { ["com\($0)", "lpt\($0)"] })

    /// The path of every file the user wants, `Folder/Artist - Title.m4a`. The older one of two equal names keeps it.
    /// `liked` and `singles` are the folders without a name of their own.
    public static func paths(
        _ sources: [OfflineSource], format: SongFormat, liked: String, singles: String
    ) -> [String: Track] {
        var lists: [(order: Int, id: Int, name: String, tracks: [Track])] = []
        for source in sources where !source.isSingle {
            let id = source.id.split(separator: ":").dropFirst().first.flatMap { Int($0) } ?? 0
            if source.id == OfflineSource.liked {
                lists.append((0, id, liked, source.tracks))
            } else if source.id.hasPrefix("album:") {
                let name = source.album.map { "\($0.artist.name) - \(source.name)" } ?? source.name
                lists.append((3, id, name, source.tracks))
            } else {
                lists.append((2, id, source.name, source.tracks))
            }
        }
        let alone = sources.filter(\.isSingle).flatMap(\.tracks)
        if !alone.isEmpty { lists.append((1, 0, singles, alone)) }
        lists.sort { ($0.order, $0.id) < ($1.order, $1.id) }

        var paths: [String: Track] = [:]
        var folders: Set<String> = []
        for list in lists {
            let folder = free(list.name, &folders)
            var taken: Set<String> = []
            var seen: Set<Int> = []
            for track in list.tracks.filter({ $0.isReady && seen.insert($0.id).inserted }).sorted(by: { $0.id < $1.id }) {
                let name = free("\(track.artist.name) - \(track.title)", &taken)
                paths["\(folder)/\(name).\(ending(track, format))"] = track
            }
        }
        return paths
    }

    private static func ending(_ track: Track, _ format: SongFormat) -> String {
        if format == .mp3 { return "mp3" }
        return format == .best && track.sourceAudio?.flac == true ? "flac" : "m4a"
    }

    /// With a number when something else has the name. Most drives of players do not tell "a" from "A".
    private static func free(_ text: String, _ taken: inout Set<String>) -> String {
        let plain = safe(text)
        var name = plain
        var number = 2
        while !taken.insert(name.lowercased()).inserted {
            name = "\(plain) (\(number))"
            number += 1
        }
        return name
    }

    /// One part of a path that Linux, macOS, Windows and network drives accept.
    private static func safe(_ text: String) -> String {
        var name = String.UnicodeScalarView()
        for scalar in text.precomposedStringWithCanonicalMapping.unicodeScalars {
            let isForbidden = scalar.value < 0x20 || scalar.value == 0x7f || "<>:\"/\\|?*".unicodeScalars.contains(scalar)
            name.append(isForbidden ? "_" : scalar)
        }
        var letters = Array(
            String(name).components(separatedBy: .whitespaces).filter { !$0.isEmpty }.joined(separator: " ").unicodeScalars)
        for index in letters.indices {
            guard letters[index] == "." else { break }
            letters[index] = "_"
        }
        trimEnd(&letters)
        var bytes = 0
        if let end = letters.firstIndex(where: { bytes += String($0).utf8.count; return bytes > maxBytes }) {
            letters.removeSubrange(end...)
            trimEnd(&letters)
        }
        let safe = letters.reduce(into: "") { $0.unicodeScalars.append($1) }
        let start = safe.prefix { $0 != "." }.lowercased()
        return safe.isEmpty || reserved.contains(start) ? "_\(safe)" : safe
    }

    private static func trimEnd(_ letters: inout [Unicode.Scalar]) {
        while let last = letters.last, last == "." || last == " " { letters.removeLast() }
    }
}
