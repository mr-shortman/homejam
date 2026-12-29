/// When the beginning of the next track is loaded, so that a skip is heard at once. Only the beginning: whoever skips a lot
/// should not pay with whole songs. Seconds.
public enum LoadAhead {
    /// This much of the next track is loaded.
    public static let beginning = 10.0
    /// The current track comes first: it has to be loaded this far ahead.
    static let reserve = 20.0
    /// Enough to begin without waiting for more.
    static let start = 3.0

    /// The current track, loaded up to `loaded`, can spare the connection.
    public static func isTime(position: Double, loaded: Double, duration: Double) -> Bool {
        guard duration.isFinite, duration > 0 else { return false }
        return reaches(reserve, position: position, loaded: loaded, duration: duration)
    }

    /// Playing can begin right now.
    public static func canStart(position: Double, loaded: Double, duration: Double) -> Bool {
        reaches(start, position: position, loaded: loaded, duration: duration)
    }

    private static func reaches(_ seconds: Double, position: Double, loaded: Double, duration: Double) -> Bool {
        guard position.isFinite, loaded > position else { return false }
        // The last frame may end a little before the length that the file names.
        return loaded - position >= seconds || (duration.isFinite && loaded >= duration - 0.5)
    }
}
