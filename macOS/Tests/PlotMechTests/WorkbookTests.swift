import XCTest
@testable import PlotMech

final class WorkbookTests: XCTestCase {
    func testAddingPathAfterEditingFirstColor() {
        var item = Worksheet(name: "Test")
        item.cells[0][0] = " GREEN "
        item.addPath()
        XCTAssertEqual(item.cells[0], [" GREEN ", "Path 0", "light_cyan", "Path 1"])
        XCTAssertEqual(item.cells[1], ["", "0.0", "", "0.0"])
        XCTAssertTrue(item.cells.allSatisfy { $0.count == 4 })
    }

    func testWorkbookRoundTrip() throws {
        var book = Workbook()
        book.sheets.append(Worksheet(name: "Alternative"))
        book.sheets[1].mode = .linked
        book.sheets[1].source = "% BEGIN PLOTMECH DATA\n% END PLOTMECH DATA"
        book.sheets[1].settings.ymin = -50
        let data = try JSONEncoder().encode(book)
        let copy = try JSONDecoder().decode(Workbook.self, from: data)
        XCTAssertEqual(copy.sheets.count, 2)
        XCTAssertNotEqual(copy.sheets[0].id, book.sheets[0].id)
        XCTAssertEqual(copy.sheets[1].source, book.sheets[1].source)
        XCTAssertEqual(copy.sheets[1].settings, book.sheets[1].settings)
        XCTAssertEqual(copy.sheets[1].mode, .linked)
    }

    func testMissingOptionalSettingsAndMalformedRows() throws {
        let json = #"{"name":"A","cells":[["blue","Path 0"],["","0.0"]],"mode":"generated","source":""}"#
        let item = try JSONDecoder().decode(Worksheet.self, from: Data(json.utf8))
        XCTAssertEqual(item.settings, PlotSettings())
        let bad = json.replacingOccurrences(of: ",\"0.0\"", with: "")
        XCTAssertThrowsError(try JSONDecoder().decode(Worksheet.self, from: Data(bad.utf8)))
    }
}
