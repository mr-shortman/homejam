import Testing

@testable import HomejamCore

struct LoadAheadTests {
    @Test func currentTrackComesFirst() {
        #expect(!LoadAhead.isTime(position: 0, loaded: 0, duration: 200))
        #expect(!LoadAhead.isTime(position: 5, loaded: 20, duration: 200))
        #expect(LoadAhead.isTime(position: 5, loaded: 25, duration: 200))
    }

    @Test func trackThatIsLoadedToItsEnd() {
        #expect(LoadAhead.isTime(position: 190, loaded: 199.8, duration: 200))
        #expect(!LoadAhead.isTime(position: 190, loaded: 195, duration: 200))
        #expect(LoadAhead.isTime(position: 0, loaded: 12, duration: 12))
    }

    @Test func unknownLength() {
        #expect(!LoadAhead.isTime(position: 0, loaded: 60, duration: .nan))
        #expect(!LoadAhead.isTime(position: 0, loaded: 60, duration: 0))
    }

    @Test func beginsWithWhatIsThere() {
        #expect(LoadAhead.canStart(position: 0, loaded: 10, duration: 200))
        #expect(!LoadAhead.canStart(position: 0, loaded: 1, duration: 200))
        #expect(!LoadAhead.canStart(position: 42, loaded: 10, duration: 200))
    }
}
