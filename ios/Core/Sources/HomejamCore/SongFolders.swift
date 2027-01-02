/// Where the downloaded songs lie: in the app as `{youtubeId}.m4a`, or in a folder the user chose under the names of
/// `DownloadNames`. New songs go to the current folder. A song that is here under another path or in an earlier folder is copied,
/// and what is not wanted goes only when its song is complete under the new paths. So everything plays all the time, and a move
/// may stop at any time. The folder of the app is always one of them: iOS finishes downloads while the phone is locked, when the
/// chosen folder may be closed.
///
/// Which song a file is stands in a hidden file next to them: the address of a folder can change, its content goes with it.
import Foundation

public final class SongFolders: @unchecked Sendable {
    /// Made inside of the folder the user picks, so everything in it is ours to delete.
    public static let name = "Homejam"

    public let app: URL
    private let lock = NSLock()
    private let moving = NSLock()
    /// One song after the other: a download may end while the songs move.
    private let working = NSLock()
    /// Nil while the chosen folder cannot be found.
    private var current: URL?
    private var earlier: [URL] = []
    /// The paths of every wanted song in the chosen folder, by YouTube id. Without any it is called there as in the app.
    private var wanted: [String: [String]] = [:]
    /// What lies in the folders, as long as nobody looks again (`stored`).
    private var shelves: [URL: Shelf] = [:]

    private struct Song {
        var folder: URL
        var path: String
        var bytes: Int
        var url: URL { folder.appending(path: path) }
    }

    private struct Shelf {
        /// YouTube ids by path, also of files that are gone.
        var names: [String: String] = [:]
        /// The files that can be played, by YouTube id.
        var songs: [String: [Song]] = [:]

        mutating func set(_ song: Song, _ id: String) {
            songs[id, default: []].removeAll { $0.path == song.path }
            songs[id, default: []].append(song)
        }

        mutating func remove(_ path: String, _ id: String) {
            songs[id]?.removeAll { $0.path == path }
            if songs[id]?.isEmpty == true { songs[id] = nil }
        }
    }

    public init(app: URL) {
        self.app = app
        current = app
    }

    public func use(_ folder: URL?, earlier others: [URL]) {
        lock.withLock {
            current = folder
            earlier = others.filter { $0 != folder && $0 != app } + (folder == app ? [] : [app])
            shelves = [:]
        }
    }

    public func want(_ paths: [String: [String]]) { lock.withLock { wanted = paths } }

    private var all: [URL] { lock.withLock { (current.map { [$0] } ?? []) + earlier } }

    /// False when the chosen folder was deleted, or is on a drive that is not connected.
    public var isReachable: Bool {
        guard let folder = lock.withLock({ current }) else { return false }
        return Self.exists(folder)
    }

    private static func exists(_ folder: URL) -> Bool {
        (try? folder.resourceValues(forKeys: [.isDirectoryKey]))?.isDirectory == true
    }

    /// A folder of our own in what the user picked: another device or an earlier installation may use the one that is there.
    public static func create(in picked: URL) throws -> URL {
        var number = 1
        while true {
            let folder = picked.appending(path: number == 1 ? name : "\(name) \(number)", directoryHint: .isDirectory)
            if !FileManager.default.fileExists(atPath: folder.path) {
                try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: false)
                return folder
            }
            number += 1
        }
    }

    // MARK: Files

    private static let namesFile = ".homejam.json"

    /// The path of a song in the app. In a folder only downloads from before they had names are called that.
    public static func plain(_ youtubeId: String) -> String { "\(youtubeId).m4a" }

    private static func plainId(_ path: String) -> String? {
        guard path.hasSuffix(".m4a") else { return nil }
        let id = path.dropLast(4)
        return id.allSatisfy { $0.isASCII && ($0.isLetter || $0.isNumber || $0 == "-" || $0 == "_") } ? String(id) : nil
    }

    /// Empty for a folder that cannot be reached, which is asked again next time.
    private func shelf<T>(_ folder: URL, _ read: (Shelf) -> T) -> T {
        if let known = lock.withLock({ shelves[folder].map(read) }) { return known }
        guard Self.exists(folder) else { return read(Shelf()) }
        let new = Self.look(in: folder)
        return lock.withLock {
            shelves[folder] = shelves[folder] ?? new
            return read(shelves[folder] ?? new)
        }
    }

    private static func look(in folder: URL) -> Shelf {
        let data = try? Data(contentsOf: folder.appending(path: namesFile))
        var shelf = Shelf(names: data.flatMap { try? JSONDecoder().decode([String: String].self, from: $0) } ?? [:])
        let folders = Set(shelf.names.keys.compactMap { $0.contains("/") ? $0.split(separator: "/").first.map(String.init) : nil })
        for prefix in [""] + folders.sorted() {
            // A new URL, because an old one remembers what it was asked before.
            let url = URL(filePath: folder.path, directoryHint: .isDirectory).appending(path: prefix, directoryHint: .isDirectory)
            let files = try? FileManager.default.contentsOfDirectory(at: url, includingPropertiesForKeys: Array(keys))
            for file in files ?? [] {
                let path = prefix.isEmpty ? file.lastPathComponent : "\(prefix)/\(file.lastPathComponent)"
                guard let id = shelf.names[path] ?? plainId(path), let bytes = bytes(file) else { continue }
                shelf.set(Song(folder: folder, path: path, bytes: bytes), id)
            }
        }
        return shelf
    }

    private func name(_ path: String, in folder: URL, _ id: String?) throws {
        var names = shelf(folder, \.names)
        guard names[path] != id else { return }
        names[path] = id
        try JSONEncoder().encode(names).write(to: folder.appending(path: Self.namesFile), options: .atomic)
        lock.withLock { shelves[folder]?.names = names }
    }

    private static let keys: Set<URLResourceKey> = {
        #if canImport(Darwin)
            [.fileSizeKey, .isDirectoryKey, .ubiquitousItemDownloadingStatusKey]
        #else
            [.fileSizeKey, .isDirectoryKey]
        #endif
    }()

    /// Nil when it cannot be played now.
    private static func bytes(_ file: URL) -> Int? {
        guard let values = try? file.resourceValues(forKeys: keys), values.isDirectory != true else { return nil }
        #if canImport(Darwin)
            // iCloud Drive took the content back to the cloud: useless without a connection.
            if values.ubiquitousItemDownloadingStatus == .notDownloaded { return nil }
        #endif
        return values.fileSize
    }

    /// All files of a song, those in the current folder first.
    private func songs(_ id: String) -> [Song] { all.flatMap { shelf($0) { $0.songs[id] ?? [] } } }

    private var ids: Set<String> { all.reduce(into: []) { ids, folder in ids.formUnion(shelf(folder) { $0.songs.keys }) } }

    /// Bytes per YouTube id of everything that can be played now.
    public var known: [String: Int] { ids.reduce(into: [:]) { sizes, id in sizes[id] = bytes(of: id) } }

    /// The same after looking at the folders again.
    public func stored() -> [String: Int] {
        lock.withLock { shelves = [:] }
        return known
    }

    /// Of all files of the song, nil when there is none.
    public func bytes(of youtubeId: String) -> Int? {
        let files = songs(youtubeId)
        return files.isEmpty ? nil : files.reduce(0) { $0 + $1.bytes }
    }

    public func file(_ youtubeId: String) -> URL? {
        songs(youtubeId).first { FileManager.default.fileExists(atPath: $0.url.path) }?.url
    }

    private func pathsOf(_ id: String) -> [String]? {
        lock.withLock {
            guard let paths = wanted[id] else { return nil }
            return current == app || paths.isEmpty ? [Self.plain(id)] : paths
        }
    }

    /// Paths of the song that are empty in the current folder.
    private func gaps(_ id: String, _ files: [Song]) -> [String] {
        let target = lock.withLock { current }
        let here = Set(files.filter { $0.folder == target }.map(\.path))
        return (pathsOf(id) ?? []).filter { !here.contains($0) }
    }

    /// A file with tags is good for every folder that wants it under the same name. The app takes every AAC file.
    private static func source(_ path: String, _ files: [Song]) -> Song? {
        guard path.contains("/") else { return files.first { $0.path.hasSuffix(".m4a") } }
        let name = path.split(separator: "/").last
        return files.first { $0.path.contains("/") && $0.path.split(separator: "/").last == name }
    }

    /// The first path that has to be loaded from the server.
    public func missing(_ youtubeId: String) -> String? {
        let files = songs(youtubeId)
        return gaps(youtubeId, files).first { Self.source($0, files) == nil }
    }

    /// The files nobody needs: of a song that is not wanted, or that is complete elsewhere.
    private func leftovers(_ id: String, _ files: [Song]) -> [Song] {
        guard let paths = pathsOf(id) else { return files }
        guard gaps(id, files).isEmpty else { return [] }
        let target = lock.withLock { current }
        return files.filter { $0.folder != target || !paths.contains($0.path) }
    }

    /// Takes over a finished download and says how large the song is now.
    public func save(_ download: URL, as youtubeId: String, path: String? = nil) -> Int? {
        let path = path ?? Self.plain(youtubeId)
        let target = lock.withLock { current }
        for folder in [target, app].compactMap({ $0 }) where Self.exists(folder) {
            let done: Void? = working.withLock { try? copy(download, as: youtubeId, to: folder, path) }
            guard done != nil else { continue }
            try? settle(youtubeId)
            return bytes(of: youtubeId)
        }
        return nil
    }

    /// Next to its place first, so whatever has its final name is complete.
    private func copy(_ source: URL, as youtubeId: String, to folder: URL, _ path: String) throws {
        let files = FileManager.default
        let target = folder.appending(path: path)
        let part = folder.appending(path: "\(path).part")
        try? files.removeItem(at: part)
        do {
            if path.contains("/") { try files.createDirectory(at: target.deletingLastPathComponent(), withIntermediateDirectories: true) }
            try files.copyItem(at: source, to: part)
            // Another song may have the name, and the new one is noted before it is there.
            try? files.removeItem(at: target)
            if let other = shelf(folder, { $0.names[path] }) { lock.withLock { shelves[folder]?.remove(path, other) } }
            if path.contains("/") { try name(path, in: folder, youtubeId) }
            try files.moveItem(at: part, to: target)
            let song = Song(folder: folder, path: path, bytes: Self.bytes(URL(filePath: target.path)) ?? 0)
            lock.withLock { shelves[folder]?.set(song, youtubeId) }
        } catch {
            try? files.removeItem(at: part)
            throw error
        }
    }

    private func remove(_ song: Song, _ id: String) {
        try? FileManager.default.removeItem(at: song.url)
        // In use, or the folder is closed.
        guard Self.exists(song.folder), !FileManager.default.fileExists(atPath: song.url.path) else { return }
        lock.withLock { shelves[song.folder]?.remove(song.path, id) }
        guard song.path.contains("/") else { return }
        try? name(song.path, in: song.folder, nil)
        Self.removeIfEmpty(song.url.deletingLastPathComponent())
    }

    /// Copies what is here already, and deletes what nobody needs when the song is complete.
    private func settle(_ id: String) throws {
        try working.withLock {
            let files = songs(id)
            guard let target = lock.withLock({ current }), Self.exists(target) else { return }
            for path in gaps(id, files) {
                if let source = Self.source(path, files) { try copy(source.url, as: id, to: target, path) }
            }
            for song in leftovers(id, songs(id)) { remove(song, id) }
        }
    }

    public func delete(_ youtubeId: String) { for song in songs(youtubeId) { remove(song, youtubeId) } }

    // MARK: Moving

    /// Deletes what no list wants any more. What waits for a copy or a download stays.
    public func clean() {
        for id in ids where pathsOf(id) == nil { delete(id) }
    }

    /// Whether there is something to do that needs no network.
    public var hasToMove: Bool {
        guard isReachable else { return false }
        let others = lock.withLock { earlier }
        let isBusy = ids.contains { id in
            let files = songs(id)
            return !leftovers(id, files).isEmpty || gaps(id, files).contains { Self.source($0, files) != nil }
        }
        return isBusy || others.contains { $0 != app && Self.exists($0) && shelf($0, \.songs.isEmpty) }
    }

    /// Brings the songs under the right names in the current folder and says which folders are not needed any more. Throws only
    /// when there is no room left; everything else is tried again next time.
    public func move() throws -> [URL] {
        try moving.withLock {
            let (target, others) = lock.withLock { (current, earlier) }
            guard let target, Self.exists(target) else { return [] }
            for id in ids.sorted() {
                // Chosen again meanwhile.
                guard lock.withLock({ current }) == target else { return [] }
                do { try settle(id) } catch { if Self.isFull(error) { throw error } }
            }
            var left: [URL] = []
            for folder in others where folder != app && Self.exists(folder) && shelf(folder, \.songs.isEmpty) {
                Self.removeIfEmpty(folder)
                left.append(folder)
            }
            lock.withLock { if current == target { earlier.removeAll(where: left.contains) } }
            return left
        }
    }

    /// Files of somebody else keep the folder.
    private static func removeIfEmpty(_ folder: URL) {
        let files = FileManager.default
        guard let content = try? files.contentsOfDirectory(atPath: folder.path) else { return }
        if content.allSatisfy({ $0 == namesFile }) { try? files.removeItem(at: folder) }
    }

    private static func isFull(_ error: Error) -> Bool {
        let error = error as NSError
        if error.domain == NSCocoaErrorDomain && error.code == CocoaError.fileWriteOutOfSpace.rawValue { return true }
        if error.domain == NSPOSIXErrorDomain && error.code == Int(ENOSPC) { return true }
        return (error.userInfo[NSUnderlyingErrorKey] as? Error).map(isFull) ?? false
    }
}
