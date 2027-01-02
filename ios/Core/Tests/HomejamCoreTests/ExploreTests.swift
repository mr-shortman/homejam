import Foundation
import Testing

@testable import HomejamCore

@Suite struct ExploreTests {
    private func song(_ number: Int, available: Bool = true) -> YtMusicTrack {
        YtMusicTrack(
            youtubeId: available ? "video\(number)" : nil, title: "Song \(number)", artists: ["Band"], album: "Record", durationS: 200)
    }

    private var songs: [YtMusicTrack] { [song(1, available: false), song(2), song(3), song(4, available: false), song(5)] }

    @Test func theRestOfTheListFollows() {
        let chosen = InstantSong(songs, from: 1)
        #expect(chosen?.title == "Song 2")
        #expect(chosen?.then?.map(\.title) == ["Song 3", "Song 5"])
        #expect(InstantSong(songs, from: 4)?.then == [])
        #expect(InstantSong(songs, from: 0) == nil)
    }

    @Test func aListBeginsWithItsFirstSong() {
        #expect(InstantSong(songs)?.title == "Song 2")
        #expect(InstantSong([]) == nil)
    }

    @Test func withTheShuffleAllOthersFollow() {
        #expect(InstantSong(songs, from: 2, shuffle: true)?.then?.map(\.title) == ["Song 2", "Song 5"])
        let any = InstantSong(songs, shuffle: true)
        #expect(any?.then?.count == 2)
        #expect(any.map { chosen in chosen.then?.contains { $0.title == chosen.title } } == false)
    }

    @Test func aSongOfTheLibraryIsNamedByItsId() {
        let mine = YtMusicTrack(youtubeId: "upload", title: "Mine", artists: ["Band"], track: track(9))
        let start = ListStart([mine, song(2), mine])
        #expect(start?.song.track?.id == 9)
        #expect(start?.then.map(\.youtubeId) == ["video2", nil])
        #expect(start?.then.map(\.trackId) == [nil, 9])
    }

    @Test func aListKnowsWhichWeekItIsFrom() throws {
        func list(_ kind: String) -> ExploreList { ExploreList(id: 1, kind: kind, day: "2026-11-02", number: 1, artists: [], covers: []) }
        let monday = try #require(list("week").date)
        #expect(!list("week").isOfLastWeek(now: monday.addingTimeInterval(6.9 * 24 * 3600)))
        #expect(list("week").isOfLastWeek(now: monday.addingTimeInterval(7 * 24 * 3600)))
        #expect(!list("day").isOfLastWeek(now: monday.addingTimeInterval(8 * 24 * 3600)))
    }

    @Test func anOlderServerHasNoCard() throws {
        #expect(try JSONDecoder().decode(HomeData.self, from: Data("{}".utf8)).exploreCovers == nil)
    }
}
