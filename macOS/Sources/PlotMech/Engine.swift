import Foundation

/// A one-shot local helper. Only explicit Run or PDF export sends a compile request.
enum Engine {
    struct Request: Encodable {
        let action: String
        let sheet: Worksheet
        let output: String?
    }
    struct Response: Decodable {
        let source: String?
        let error: String?
    }

    static func source(for sheet: Worksheet) async throws -> String {
        try await Task.detached {
            try invoke(Request(action: "source", sheet: sheet, output: nil))
        }.value
    }

    static func compile(_ sheet: Worksheet) async throws -> Data {
        try await Task.detached {
            let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: false)
            defer { try? FileManager.default.removeItem(at: folder) }
            let pdf = folder.appendingPathComponent("profile.pdf")
            _ = try invoke(Request(action: "compile", sheet: sheet, output: pdf.path))
            return try Data(contentsOf: pdf)
        }.value
    }

    private static func invoke(_ request: Request) throws -> String {
        guard let helper = Bundle.main.resourceURL?.appendingPathComponent("engine/engine"),
              FileManager.default.isExecutableFile(atPath: helper.path)
        else { throw PlotError("Missing rendering engine. Rebuild PlotMech with script/build_and_run.sh.") }
        let data = try JSONEncoder().encode(request)
        let process = Process()
        let input = Pipe()
        let output = Pipe()
        process.executableURL = helper
        process.standardInput = input
        process.standardOutput = output
        try process.run()
        do {
            try input.fileHandleForWriting.write(contentsOf: data)
            try input.fileHandleForWriting.close()
        } catch {
            try? input.fileHandleForWriting.close()
            if process.isRunning { process.terminate() }
            throw error
        }
        let result = output.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        let response = try? JSONDecoder().decode(Response.self, from: result)
        if let message = response?.error { throw PlotError(message) }
        guard process.terminationStatus == 0, let source = response?.source else {
            throw PlotError("The rendering engine did not finish. Check your PlotMech installation.")
        }
        return source
    }
}
