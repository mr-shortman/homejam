import Foundation
import Testing

@testable import HomejamCore

private struct Place {
    let root = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
    let app: URL
    let folders: SongFolders

    init() throws {
        app = root.appending(path: "app", directoryHint: .isDirectory)
        try FileManager.default.createDirectory(at: app, withIntermediateDirectories: true)
        folders = SongFolders(app: app)
    }

    func picked(_ name: String) throws -> URL {
        let url = root.appending(path: name, directoryHint: .isDirectory)
        try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        return url
    }

    @discardableResult func save(_ id: String, _ path: String? = nil) throws -> Int? {
        let download = root.appending(path: "download")
        try Data(id.utf8).write(to: download)
        return folders.save(download, as: id, path: path)
    }

    /// Paths of the songs, without the hidden file.
    func songs(_ folder: URL) -> [String] {
        ((try? FileManager.default.subpathsOfDirectory(atPath: folder.path)) ?? ["missing"])
            .filter { $0.contains(".") && !$0.hasPrefix(".") }.sorted()
    }

    func names(_ folder: URL) -> [String] {
        ((try? FileManager.default.contentsOfDirectory(atPath: folder.path)) ?? ["missing"]).sorted()
    }
}

@Test func songsMoveToAnotherFolderAndBack() throws {
    let place = try Place()
    place.folders.want(["one": [], "two": []])
    #expect(try place.save("one") == 3)
    try place.save("two")
    let own = try SongFolders.create(in: place.picked("Music"))
    place.folders.use(own, earlier: [])
    #expect(place.folders.hasToMove)
    #expect(place.folders.stored() == ["one": 3, "two": 3])

    #expect(try place.folders.move() == [])
    #expect(!place.folders.hasToMove)
    #expect(place.names(own) == ["one.m4a", "two.m4a"])
    #expect(place.names(place.app) == [])
    #expect(place.folders.file("one") == own.appending(path: "one.m4a"))

    place.folders.use(place.app, earlier: [own])
    #expect(try place.folders.move() == [own])
    #expect(place.names(place.app) == ["one.m4a", "two.m4a"])
    #expect(place.names(own) == ["missing"])
    #expect(try String(contentsOf: #require(place.folders.file("two")), encoding: .utf8) == "two")
}

@Test func foldersOfOthersStayAsTheyAre() throws {
    let place = try Place()
    let music = try place.picked("Music")
    let other = try SongFolders.create(in: music)
    try Data("x".utf8).write(to: other.appending(path: "other.m4a"))
    let own = try SongFolders.create(in: music)
    #expect(own.lastPathComponent == "Homejam 2")
    place.folders.use(own, earlier: [])
    place.folders.want(["one": [], "two": []])
    try place.save("one")
    try Data("x".utf8).write(to: own.appending(path: "my notes.m4a"))
    #expect(place.folders.stored() == ["one": 3])

    place.folders.use(place.app, earlier: [own])
    #expect(try place.folders.move() == [own])
    #expect(place.names(own) == ["my notes.m4a"])
    #expect(place.names(other) == ["other.m4a"])
}

@Test func theAppKeepsSongsWhileTheFolderIsClosed() throws {
    let place = try Place()
    let music = try place.picked("Music")
    let own = try SongFolders.create(in: music)
    place.folders.use(own, earlier: [])
    place.folders.want(["one": [], "two": []])
    try place.save("one")
    let away = place.root.appending(path: "away")
    try FileManager.default.moveItem(at: music, to: away)
    #expect(!place.folders.isReachable)
    #expect(!place.folders.hasToMove)
    #expect(place.folders.stored() == [:])
    #expect(try place.save("two") == 3)
    #expect(place.folders.stored() == ["two": 3])
    #expect(try place.folders.move() == [])

    try FileManager.default.moveItem(at: away, to: music)
    #expect(place.folders.isReachable)
    #expect(place.folders.hasToMove)
    #expect(try place.folders.move() == [])
    #expect(place.names(own) == ["one.m4a", "two.m4a"])

    // The bookmark leads nowhere.
    place.folders.use(nil, earlier: [])
    #expect(!place.folders.isReachable)
    place.folders.delete("two")
    #expect(place.names(own) == ["one.m4a", "two.m4a"])
}

@Test func aFolderOfTheUserHasNames() throws {
    let place = try Place()
    let own = try SongFolders.create(in: place.picked("Stick"))
    place.folders.use(own, earlier: [])
    place.folders.want(["one": ["Party/A - One.m4a", "Chill/A - One.m4a"], "two": ["Party/A - Two.m4a"]])
    #expect(place.folders.missing("one") == "Party/A - One.m4a")
    #expect(try place.save("one", "Party/A - One.m4a") == 6)
    #expect(place.folders.missing("one") == nil)
    try place.save("two", "Party/A - Two.m4a")
    #expect(place.songs(own) == ["Chill/A - One.m4a", "Party/A - One.m4a", "Party/A - Two.m4a"])

    // It still knows after a restart which song is which. The playlist has another name, the other one is gone.
    let again = SongFolders(app: place.app)
    again.use(own, earlier: [])
    #expect(again.stored() == ["one": 6, "two": 3])
    again.want(["one": ["Party 2/A - One.m4a"]])
    again.clean()
    #expect(again.missing("one") == nil)
    #expect(again.hasToMove)
    #expect(try again.move() == [])
    #expect(!again.hasToMove)
    #expect(place.songs(own) == ["Party 2/A - One.m4a"])
    #expect(place.names(own) == [".homejam.json", "Party 2"])
    #expect(again.file("one") == own.appending(path: "Party 2/A - One.m4a"))
}

@Test func aFolderGetsFilesWithTagsAndTheAppTakesThemBack() throws {
    let place = try Place()
    let wanted = ["one": ["Party/A - One.m4a"], "two": ["Party/A - Two.mp3"]]
    place.folders.want(wanted)
    try place.save("one")
    try place.save("two")
    let own = try SongFolders.create(in: place.picked("Stick"))
    place.folders.use(own, earlier: [])
    #expect(!place.folders.hasToMove)
    #expect(place.folders.missing("one") == "Party/A - One.m4a")
    #expect(place.folders.stored() == ["one": 3, "two": 3])
    try place.save("one", "Party/A - One.m4a")
    try place.save("two", "Party/A - Two.mp3")
    #expect(place.names(place.app) == [])

    // The app only takes AAC, the other one plays until it is loaded.
    place.folders.use(place.app, earlier: [own])
    #expect(place.folders.hasToMove)
    #expect(try place.folders.move() == [])
    #expect(place.names(place.app) == ["one.m4a"])
    #expect(place.songs(own) == ["Party/A - Two.mp3"])
    #expect(place.folders.missing("two") == "two.m4a")
    #expect(!place.folders.hasToMove)
    try place.save("two")
    #expect(place.folders.hasToMove)
    #expect(try place.folders.move() == [own])
    #expect(place.names(own) == ["missing"])
}

@Test func aFileWithTagsWaitsInTheAppForItsFolder() throws {
    let place = try Place()
    let music = try place.picked("Stick")
    let own = try SongFolders.create(in: music)
    place.folders.use(own, earlier: [])
    place.folders.want(["one": ["Party/A - One.flac"]])
    let away = place.root.appending(path: "away")
    try FileManager.default.moveItem(at: music, to: away)
    #expect(try place.save("one", "Party/A - One.flac") == 3)
    #expect(place.folders.stored() == ["one": 3])
    try FileManager.default.moveItem(at: away, to: music)
    #expect(place.folders.missing("one") == nil)
    #expect(place.folders.hasToMove)
    #expect(try place.folders.move() == [])
    #expect(place.songs(own) == ["Party/A - One.flac"])
    #expect(place.songs(place.app) == [])
}

@Test func filesFromBeforeGetNames() throws {
    let place = try Place()
    let own = try SongFolders.create(in: place.picked("Stick"))
    place.folders.use(own, earlier: [])
    place.folders.want(["one": []])
    try place.save("one")
    #expect(place.names(own) == ["one.m4a"])
    #expect(place.folders.missing("one") == nil)
    place.folders.want(["one": ["Party/A - One.m4a"]])
    #expect(place.folders.missing("one") == "Party/A - One.m4a")
    try place.save("one", "Party/A - One.m4a")
    #expect(place.songs(own) == ["Party/A - One.m4a"])
    // Another song takes the name.
    place.folders.want(["two": ["Party/A - One.m4a"]])
    try place.save("two", "Party/A - One.m4a")
    #expect(place.folders.stored() == ["two": 3])
}

private struct NameCase: Decodable, CustomTestStringConvertible {
    struct Source: Decodable {
        var key: String
        var name: String
        var artist: String?
        var tracks: [Row]
    }
    /// Id, title, artist and whether there is a FLAC file.
    struct Row: Decodable {
        var track: Track

        init(from decoder: Decoder) throws {
            var row = try decoder.unkeyedContainer()
            track = Track(
                id: try row.decode(Int.self), youtubeId: "", title: try row.decode(String.self),
                artist: ArtistRef(id: 1, name: try row.decode(String.self)), status: "ready")
            track.sourceAudio = SourceAudio(codec: "x", sizeBytes: 0, lossless: false, flac: try row.decode(Bool.self))
        }
    }
    var why: String
    var format: SongFormat
    var sources: [Source]
    var files: [String: Int]

    var testDescription: String { why }

    static let all: [NameCase] = {
        var root = URL(fileURLWithPath: #filePath)
        for _ in 0..<5 { root.deleteLastPathComponent() }
        return try! JSONDecoder().decode([NameCase].self, from: Data(contentsOf: root.appending(path: "shared/download-names.json")))
    }()
}

@Test(arguments: NameCase.all) private func namesOfDownloads(_ item: NameCase) {
    let sources = item.sources.map { source in
        OfflineSource(
            id: source.key, name: source.name, tracks: source.tracks.map(\.track),
            album: source.artist.map { Album(id: 1, title: source.name, artist: ArtistRef(id: 1, name: $0), trackCount: 0) })
    }
    let paths = DownloadNames.paths(sources, format: item.format, liked: "Liked", singles: "Singles")
    #expect(paths.mapValues(\.id) == item.files)
}
