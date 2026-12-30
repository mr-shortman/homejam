/// Songs may come directly from a node with a faster line than the server (`node_music.py`). The player of iOS might take
/// the login along to an address it is sent to, so the address is asked for before and opened without the login. When
/// the way does not work, the song comes from the server. The same rules as in `player/direct.ts`.
import Foundation

public struct DirectAddress: Decodable, Sendable {
    public var url: String?
}

/// A node that this device can prefer for its songs.
public struct SongNode: Decodable, Identifiable, Sendable {
    public var id: Int
    public var name: String
    public var ready: Bool
}

public struct DirectSongs {
    /// So many songs in a row that only came from the server: then something is in the way, for example a company network.
    static let failures = 3
    static let restS: TimeInterval = 600
    /// The address works for at least six hours. One that waited for long is asked for again.
    static let keptS: TimeInterval = 3600

    private struct Known {
        var url: URL?
        var at: Date
    }

    private var known: [String: Known] = [:]
    private var asking: Set<String> = []
    private var failed: Set<String> = []
    private var inARow = 0
    private var restsUntil = Date.distantPast

    public init() {}

    static func key(_ track: Track, _ lossless: Bool) -> String { "\(track.youtubeId) \(lossless)" }

    /// `prefer` is what this device wants first (`NetworkGate.songSource`).
    public static func path(_ track: Track, lossless: Bool, prefer: String? = nil) -> String {
        "/api/tracks/\(track.id)/direct?lossless=\(lossless)" + (prefer.map { "&prefer=\($0)" } ?? "")
    }

    /// The address on a node, if it was asked for and there is one.
    public func url(_ track: Track, lossless: Bool, now: Date = Date()) -> URL? {
        guard !failed.contains(track.youtubeId), now >= restsUntil, let entry = known[Self.key(track, lossless)],
            now.timeIntervalSince(entry.at) < Self.keptS
        else { return nil }
        return entry.url
    }

    /// Whether to ask the server for the way to this song. From then on it is on its way until `answered`.
    public mutating func shouldAsk(_ track: Track, lossless: Bool, now: Date = Date()) -> Bool {
        let key = Self.key(track, lossless)
        guard !failed.contains(track.youtubeId), now >= restsUntil, !asking.contains(key) else { return false }
        if let entry = known[key], now.timeIntervalSince(entry.at) < Self.keptS { return false }
        asking.insert(key)
        return true
    }

    public func isAsking(_ track: Track, lossless: Bool) -> Bool { asking.contains(Self.key(track, lossless)) }

    /// `address` nil: it comes from the server.
    public mutating func answered(_ track: Track, lossless: Bool, _ address: String?, now: Date = Date()) {
        let key = Self.key(track, lossless)
        asking.remove(key)
        known = known.filter { now.timeIntervalSince($0.value.at) < Self.keptS }
        let url = address.flatMap(URL.init(string:)).flatMap { $0.scheme == "https" ? $0 : nil }
        known[key] = Known(url: url, at: now)
    }

    public mutating func worked() { inARow = 0 }

    public mutating func hasFailed(_ track: Track, now: Date = Date()) {
        failed.insert(track.youtubeId)
        inARow += 1
        guard inARow >= Self.failures else { return }
        restsUntil = now.addingTimeInterval(Self.restS)
        inARow = 0
        failed.removeAll()
    }

    /// Another wish: the known ways lead to the wrong place.
    public mutating func forget() { self = DirectSongs() }

    /// Another network, another chance.
    public mutating func reset() {
        failed.removeAll()
        inARow = 0
        restsUntil = .distantPast
    }
}
