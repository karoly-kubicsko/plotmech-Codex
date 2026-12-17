import SwiftUI
import UniformTypeIdentifiers

extension UTType {
    static let plotMechWorkbook = UTType(exportedAs: "org.plotmech.workbook", conformingTo: .json)
}

struct PlotError: LocalizedError {
    var message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}

struct PlotSettings: Codable, Equatable {
    var width: Double = 0
    var height: Double = 19
    var font: Double = 11
    var line: Double = 3
    var decimals = 1
    var ymin: Double?
    var ymax: Double?
    var labels = true
    var values = true

    init() {}

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        width = try c.decodeIfPresent(Double.self, forKey: .width) ?? width
        height = try c.decodeIfPresent(Double.self, forKey: .height) ?? height
        font = try c.decodeIfPresent(Double.self, forKey: .font) ?? font
        line = try c.decodeIfPresent(Double.self, forKey: .line) ?? line
        decimals = try c.decodeIfPresent(Int.self, forKey: .decimals) ?? decimals
        ymin = try c.decodeIfPresent(Double.self, forKey: .ymin)
        ymax = try c.decodeIfPresent(Double.self, forKey: .ymax)
        labels = try c.decodeIfPresent(Bool.self, forKey: .labels) ?? true
        values = try c.decodeIfPresent(Bool.self, forKey: .values) ?? true
        guard (width == 0 || (5...200).contains(width)), (5...100).contains(height),
              (6...24).contains(font), (0.1...12).contains(line), (0...6).contains(decimals)
        else { throw PlotError("Plot settings are outside the allowed range.") }
    }
}

enum SourceMode: String, Codable { case generated, linked, manual }

struct Worksheet: Identifiable, Codable, Equatable {
    var id = UUID() // Session identity persists through Undo, never exported to the file.
    var name: String
    var cells: [[String]]
    var settings = PlotSettings()
    var mode: SourceMode = .generated
    var source = ""

    enum CodingKeys: CodingKey { case name, cells, settings, mode, source }

    init(name: String) {
        self.name = name
        cells = [["red", "Path 0"], ["", "0.0"]] + Array(repeating: ["", ""], count: 18)
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        name = try c.decode(String.self, forKey: .name)
        cells = try c.decode([[String]].self, forKey: .cells)
        settings = try c.decodeIfPresent(PlotSettings.self, forKey: .settings) ?? settings
        mode = try c.decode(SourceMode.self, forKey: .mode)
        source = try c.decode(String.self, forKey: .source)
        guard !name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              cells.count >= 2, !cells[0].isEmpty, cells[0].count.isMultiple(of: 2),
              cells.allSatisfy({ $0.count == cells[0].count })
        else { throw PlotError("Each sheet needs a name and a pair of columns per path.") }
    }

    mutating func addPath() { Self.appendPath(to: &cells) }

    static func appendPath(to cells: inout [[String]]) {
        let colors = ["red", "green", "light_cyan", "dark_pink", "Nblue", "olive_green", "yellow", "deep_purple"]
        let index = cells[0].count / 2
        let used = Set(stride(from: 0, to: cells[0].count, by: 2).map {
            cells[0][$0].trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        })
        let color = colors.indices.lazy.map { colors[(index + $0) % colors.count] }
            .first { !used.contains($0.lowercased()) } ?? colors[index % colors.count]
        cells[0] += [color, "Path \(index)"]
        cells[1] += ["", "0.0"]
        for row in 2..<cells.count { cells[row] += ["", ""] }
    }
}

struct Workbook: FileDocument, Codable {
    static var readableContentTypes: [UTType] { [.plotMechWorkbook] }
    private var version = 1
    var sheets = [Worksheet(name: "Sheet 1")]

    init() {}

    init(configuration: ReadConfiguration) throws {
        guard let data = configuration.file.regularFileContents else {
            throw CocoaError(.fileReadCorruptFile)
        }
        self = try JSONDecoder().decode(Self.self, from: data)
        guard version == 1, !sheets.isEmpty else {
            throw PlotError("Expected a version 1 workbook with at least one sheet.")
        }
    }

    func fileWrapper(configuration: WriteConfiguration) throws -> FileWrapper {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        return FileWrapper(regularFileWithContents: try encoder.encode(self))
    }

    static func reference() throws -> Worksheet {
        guard let url = Bundle.main.url(forResource: "Reference", withExtension: "plotmech"),
              let sheet = try JSONDecoder().decode(Workbook.self, from: Data(contentsOf: url)).sheets.first
        else { throw PlotError("The bundled Reference.plotmech file is missing.") }
        return sheet
    }

    static let palette: [String: [Int]] = {
        guard let url = Bundle.main.url(forResource: "palette", withExtension: "json"),
              let data = try? Data(contentsOf: url) else { return [:] }
        return (try? JSONDecoder().decode([String: [Int]].self, from: data)) ?? [:]
    }()
}
