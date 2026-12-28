import Foundation

/// A line that is too long for its place. It waits, then runs to the left until its second copy stands where the first one began,
/// and starts again from there.
public struct Marquee: Equatable, Sendable {
    /// Between the end of the line and its second copy.
    public static let gap = 48.0
    /// Before every round, so that the beginning can be read.
    public static let wait = 2.5
    /// Points per second.
    static let speed = 32.0
    /// How far the line runs until the fade at its beginning is there.
    static let fade = 12.0

    let line: Double
    let place: Double

    public init(line: Double, place: Double) {
        self.line = line
        self.place = place
    }

    /// Widths are rounded to pixels, a line that just fits must not run.
    public var runs: Bool { place > 0 && line > place + 0.5 }

    private var round: Double { line + Self.gap }

    /// How far the line has run to the left.
    public func shift(after seconds: Double) -> Double {
        guard runs, seconds > 0 else { return 0 }
        let time = seconds.truncatingRemainder(dividingBy: Self.wait + round / Self.speed)
        return max(0, time - Self.wait) * Self.speed
    }

    /// Strength of the fade at the left edge, 0 to 1: none while the line stands, so that its first letter is clear.
    public func startFade(shift: Double) -> Double {
        max(0, min(1, shift / Self.fade, (round - shift) / Self.fade))
    }
}
