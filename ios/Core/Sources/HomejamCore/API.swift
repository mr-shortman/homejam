/// Requests to `/api` with the token of this login.
import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

public struct APIError: Error, Equatable, Sendable {
    /// 0 when there was no answer.
    public let status: Int
    /// Error code of the server, or `offline`.
    public let code: String
    public let message: String
    /// Of `speaker_in_use`: who hears music on which speaker.
    public let speakers: [SpeakerUse]

    public init(status: Int, code: String, message: String = "", speakers: [SpeakerUse] = []) {
        self.status = status
        self.code = code
        self.message = message
        self.speakers = speakers
    }

    public static let offline = APIError(status: 0, code: "offline")
    public static let offlineMode = APIError(status: 0, code: "offline_mode")

    /// The server was not reached or could not answer: the request may be repeated later.
    public var isTemporary: Bool { status == 0 || status >= 500 }
}

public enum Json {
    public static func decode<T: Decodable>(_ type: T.Type, from data: Data) throws -> T {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return try decoder.decode(type, from: data)
    }

    public static func encode<T: Encodable>(_ value: T) throws -> Data {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        return try encoder.encode(value)
    }
}

/// What a `PlayerSync` needs; tests replace it.
public protocol PlayerTransport: Sendable {
    func send(_ method: String, _ path: String, body: Data?) async throws -> Data
}

/// Closed in the offline mode: then nothing of this app asks the server.
public final class NetworkGate: @unchecked Sendable {
    private let lock = NSLock()
    private var closed: Bool
    private var direct = false
    private var source: String?

    public init(closed: Bool = false) {
        self.closed = closed
    }

    public var isClosed: Bool {
        get { lock.withLock { closed } }
        set { lock.withLock { closed = newValue } }
    }

    /// The server knows a node that sends songs (`DirectSongs`).
    public var directSongs: Bool {
        get { lock.withLock { direct } }
        set { lock.withLock { direct = newValue } }
    }

    /// From where this device wants its songs first: `server`, the id of a node, or nil when the server decides.
    public var songSource: String? {
        get { lock.withLock { source } }
        set { lock.withLock { source = newValue } }
    }
}

public final class API: PlayerTransport, Sendable {
    public let gate: NetworkGate
    public let server: URL
    public let token: String?
    /// One per process.
    public let clientId: String
    private let session: URLSession

    public init(server: URL, token: String?, clientId: String, gate: NetworkGate = NetworkGate()) {
        self.gate = gate
        self.server = server
        self.token = token
        self.clientId = clientId
        let configuration = URLSessionConfiguration.ephemeral
        configuration.httpShouldSetCookies = false
        configuration.httpCookieStorage = nil
        configuration.urlCache = nil
        session = URLSession(configuration: configuration)
    }

    /// "music.example.ts.net" → `https://music.example.ts.net`; nil when it is not an address.
    public static func serverURL(from text: String) -> URL? {
        var value = text.trimmingCharacters(in: .whitespacesAndNewlines)
        if value.isEmpty { return nil }
        if !value.contains("://") { value = "https://" + value }
        guard let parts = URLComponents(string: value), let scheme = parts.scheme?.lowercased(),
            scheme == "https" || scheme == "http", let host = parts.host, !host.isEmpty
        else { return nil }
        var root = URLComponents()
        root.scheme = scheme
        root.host = host
        root.port = parts.port
        return root.url
    }

    /// The server behind what somebody typed, once it has answered. After a redirect, e.g. from http to https, it is the
    /// one that really answers: a login would not survive the redirect.
    public static func findServer(_ text: String) async throws -> URL {
        guard let server = serverURL(from: text) else { throw APIError(status: 400, code: "invalid_server") }
        struct Health: Decodable { var status: String }
        let api = API(server: server, token: nil, clientId: "")
        var request = api.request("GET", "/api/health")
        request.timeoutInterval = 10
        guard let (data, response) = try? await api.session.data(for: request),
            (response as? HTTPURLResponse)?.statusCode == 200,
            (try? Json.decode(Health.self, from: data))?.status == "ok"
        else { throw APIError(status: 0, code: "no_server") }
        return response.url.flatMap { serverURL(from: $0.absoluteString) } ?? server
    }

    public func url(_ path: String) -> URL {
        URL(string: path, relativeTo: server)!.absoluteURL
    }

    public func request(_ method: String, _ path: String) -> URLRequest {
        var request = URLRequest(url: url(path))
        request.httpMethod = method
        for (name, value) in headers { request.setValue(value, forHTTPHeaderField: name) }
        // The player sends one request after the other; one on a dead connection must not hold up the rest.
        request.timeoutInterval = path.hasPrefix("/api/player") ? 10 : Self.isCollecting(path) ? 180 : 30
        return request
    }

    /// The server first asks YouTube Music for the tracks of every release, a few per second.
    private static func isCollecting(_ path: String) -> Bool {
        path.hasPrefix("/api/ytmusic/") && path.hasSuffix("/import")
    }

    public var headers: [String: String] {
        var headers = ["X-Client-Id": clientId]
        if let token { headers["Authorization"] = "Bearer \(token)" }
        return headers
    }

    public func send(_ method: String, _ path: String, body: Data? = nil) async throws -> Data {
        if gate.isClosed { throw APIError.offlineMode }
        var request = request(method, path)
        if let body {
            request.httpBody = body
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: request)
        } catch let error as URLError where error.code == .cancelled {
            throw CancellationError()
        } catch is CancellationError {
            throw CancellationError()
        } catch {
            throw APIError.offline
        }
        guard let http = response as? HTTPURLResponse else { throw APIError.offline }
        guard (200..<300).contains(http.statusCode) else { throw Self.error(status: http.statusCode, body: data) }
        return data
    }

    /// A whole song in a file, which now belongs to the caller.
    public func song(_ track: Track) async throws -> URL {
        if gate.isClosed { throw APIError.offlineMode }
        if let file = try await directSong(track) { return file }
        let (file, response) = try await session.download(for: request("GET", MediaPath.stream(track)))
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        guard status == 200 else {
            try? FileManager.default.removeItem(at: file)
            throw APIError(status: status, code: "unknown_error")
        }
        return file
    }

    /// From a node, without the login; nil when that does not work.
    private func directSong(_ track: Track) async throws -> URL? {
        guard gate.directSongs,
            let answer = try? await get(
                DirectSongs.path(track, lossless: false, prefer: gate.songSource), as: DirectAddress.self),
            let url = answer.url.flatMap(URL.init(string:)), url.scheme == "https"
        else { return nil }
        var request = URLRequest(url: url)
        request.timeoutInterval = 10
        let loaded = try? await session.download(for: request)
        try Task.checkCancellation()
        guard let loaded else { return nil }
        if (loaded.1 as? HTTPURLResponse)?.statusCode == 200 { return loaded.0 }
        try? FileManager.default.removeItem(at: loaded.0)
        return nil
    }

    static func error(status: Int, body: Data) -> APIError {
        struct Body: Decodable {
            struct Inner: Decodable {
                var code: String
                var message: String?
                var speakers: [SpeakerUse]?
            }
            var error: Inner
        }
        guard let parsed = try? Json.decode(Body.self, from: body) else {
            // A proxy answers with a page of its own while the server is down.
            return status >= 500 ? .offline : APIError(status: status, code: "unknown_error")
        }
        return APIError(
            status: status, code: parsed.error.code, message: parsed.error.message ?? "",
            speakers: parsed.error.speakers ?? [])
    }
}

extension PlayerTransport {
    public func get<T: Decodable>(_ path: String, as type: T.Type = T.self) async throws -> T {
        try decode(try await send("GET", path, body: nil))
    }

    public func post<T: Decodable>(_ path: String, _ body: some Encodable, as type: T.Type = T.self) async throws -> T {
        try decode(try await send("POST", path, body: try Json.encode(body)))
    }

    public func patch<T: Decodable>(_ path: String, _ body: some Encodable, as type: T.Type = T.self) async throws -> T {
        try decode(try await send("PATCH", path, body: try Json.encode(body)))
    }

    /// For requests whose answer does not matter.
    public func run(_ method: String, _ path: String, _ body: some Encodable) async throws {
        _ = try await send(method, path, body: try Json.encode(body))
    }

    public func run(_ method: String, _ path: String) async throws {
        _ = try await send(method, path, body: nil)
    }

    private func decode<T: Decodable>(_ data: Data) throws -> T {
        do {
            return try Json.decode(T.self, from: data)
        } catch {
            throw APIError(status: 200, code: "unknown_error", message: String(describing: error))
        }
    }
}

/// Escapes a value for a query or a path segment.
public func escaped(_ value: String) -> String {
    var allowed = CharacterSet.alphanumerics
    allowed.insert(charactersIn: "-._~")
    return value.addingPercentEncoding(withAllowedCharacters: allowed) ?? ""
}

public func randomId() -> String {
    UUID().uuidString.replacingOccurrences(of: "-", with: "").lowercased()
}

/// Paths of files that belong to a track.
public enum MediaPath {
    /// `v` changes with the source of the track, so an old copy is never used.
    public static func stream(_ track: Track, lossless: Bool = false) -> String {
        let suffix = lossless && track.sourceAudio?.flac == true ? ".flac" : ""
        return "/api/tracks/\(track.id)/stream\(suffix)?v=\(escaped(track.youtubeId))"
    }

    /// A download is in no hurry: listeners go first on the line of the server.
    public static func download(_ track: Track) -> String { stream(track) + "&offline=1" }

    /// The same with tags, for a folder of the user. `ending` is `m4a`, `flac` or `mp3`.
    public static func file(_ track: Track, ending: String) -> String { "/api/tracks/\(track.id)/file.\(ending)" }

    public static func cover(_ coverId: String, large: Bool) -> String {
        "/api/covers/\(escaped(coverId))?size=\(large ? 600 : 120)"
    }
}
