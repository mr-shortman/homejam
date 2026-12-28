import Testing
@testable import HomejamCore

struct MarqueeTests {
    @Test func onlyALineThatIsTooLongRuns() {
        #expect(!Marquee(line: 200, place: 200.4).runs)
        #expect(!Marquee(line: 200.4, place: 200).runs)
        #expect(!Marquee(line: 200, place: 0).runs)
        #expect(Marquee(line: 260, place: 200).runs)
        #expect(Marquee(line: 100, place: 200).shift(after: 60) == 0)
    }

    @Test func waitsRunsOnceAroundAndWaitsAgain() {
        let marquee = Marquee(line: 272, place: 200)
        let round = (272 + Marquee.gap) / Marquee.speed
        #expect(marquee.shift(after: -1) == 0)
        #expect(marquee.shift(after: Marquee.wait) == 0)
        #expect(marquee.shift(after: Marquee.wait + 1) == Marquee.speed)
        // The second copy stands where the first one began: the start again is not seen.
        #expect(abs(marquee.shift(after: Marquee.wait + round - 0.001) - 320) < 0.1)
        #expect(marquee.shift(after: Marquee.wait + round + 1) == 0)
    }

    @Test func theFirstLetterIsClearWhileTheLineStands() {
        let marquee = Marquee(line: 272, place: 200)
        #expect(marquee.startFade(shift: 0) == 0)
        #expect(marquee.startFade(shift: 100) == 1)
        #expect(marquee.startFade(shift: 320) == 0)
    }
}
