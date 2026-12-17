import AppKit
import SwiftUI

/// SwiftUI owns the document (including its undo history). AppKit handles a
/// rectangular cell selection, the field editor, and the responder chain.
struct SheetGrid: NSViewRepresentable {
    @Binding var cells: [[String]]
    let palette: [String: [Int]]

    func makeNSView(context: Context) -> NSScrollView {
        let scroll = NSScrollView()
        scroll.hasVerticalScroller = true
        scroll.hasHorizontalScroller = true
        scroll.autohidesScrollers = true
        let table = PathTable()
        table.style = .fullWidth
        table.columnAutoresizingStyle = .noColumnAutoresizing
        table.allowsColumnReordering = false
        table.selectionHighlightStyle = .none
        table.usesAlternatingRowBackgroundColors = true
        table.gridStyleMask = [.solidVerticalGridLineMask, .solidHorizontalGridLineMask]
        table.intercellSpacing = NSSize(width: 1, height: 1)
        table.rowHeight = 30
        table.delegate = table
        table.dataSource = table
        scroll.documentView = table
        table.update(self)
        return scroll
    }

    func updateNSView(_ scroll: NSScrollView, context: Context) {
        (scroll.documentView as? PathTable)?.update(self)
    }
}

private struct Position: Equatable {
    var row: Int
    var column: Int
}

private final class PathTable: NSTableView, NSTableViewDelegate, NSTableViewDataSource, NSTextFieldDelegate {
    private var grid: SheetGrid?
    private var displayed: [[String]] = []
    private var lastLevels: [Int] = []
    private var anchor = Position(row: 1, column: 1)
    private var cursor = Position(row: 1, column: 1)
    private weak var editor: NSTextField?
    private var beforeEdit = ""
    private var widthInCells: Int { displayed.first?.count ?? 0 }
    private var rowsSelected: ClosedRange<Int> {
        min(anchor.row, cursor.row)...max(anchor.row, cursor.row)
    }
    private var columnsSelected: ClosedRange<Int> {
        min(anchor.column, cursor.column)...max(anchor.column, cursor.column)
    }

    func update(_ newGrid: SheetGrid) {
        let paletteChanged = grid?.palette != newGrid.palette
        grid = newGrid
        if newGrid.cells != displayed {
            let oldWidth = widthInCells
            let oldHeight = displayed.count
            if editor != nil { window?.makeFirstResponder(self) }
            show(newGrid.cells)
            if oldWidth > 0 && widthInCells > oldWidth {
                select(Position(row: 1, column: widthInCells - 1))
            } else if oldHeight > 0 && displayed.count > oldHeight {
                select(Position(row: displayed.count - 1, column: cursor.column))
            }
        } else if paletteChanged {
            refreshVisibleCells()
        }
    }

    private func show(_ data: [[String]]) {
        let oldWidth = widthInCells
        displayed = data
        guard data.count >= 2, widthInCells >= 2 else { return }
        lastLevels = stride(from: 1, to: widthInCells, by: 2).map { col in
            data.lastIndex { !$0[col].trimmingCharacters(in: .whitespaces).isEmpty } ?? 0
        }
        if oldWidth != widthInCells {
            while tableColumns.count > widthInCells + 1 {
                removeTableColumn(tableColumns.last!)
            }
            for index in (tableColumns.count - 1)..<widthInCells {
                let col = NSTableColumn(identifier: NSUserInterfaceItemIdentifier(String(index)))
                let label = index.isMultiple(of: 2)
                col.title = index == -1 ? "" : columnLetters(index) + (label ? "   State" : "   kcal/mol")
                col.minWidth = index == -1 ? 36 : 74
                col.width = index == -1 ? 42 : (label ? 136 : 110)
                addTableColumn(col)
            }
        }
        anchor = clamped(anchor)
        cursor = clamped(cursor)
        reloadData()
    }

    private func replace(_ data: [[String]]) {
        show(data)
        grid?.cells = data
    }

    private func columnLetters(_ index: Int) -> String {
        var i = index, result = ""
        while i >= 0 {
            result = String(UnicodeScalar(65 + i % 26)!) + result
            i = i / 26 - 1
        }
        return result
    }

    func numberOfRows(in tableView: NSTableView) -> Int { displayed.count }

    func tableView(_ tableView: NSTableView, viewFor tableColumn: NSTableColumn?, row: Int) -> NSView? {
        guard let id = tableColumn?.identifier, let column = Int(id.rawValue),
              column < widthInCells, displayed.indices.contains(row) else { return nil }
        let reuse = NSUserInterfaceItemIdentifier("Entry")
        let cell = makeView(withIdentifier: reuse, owner: self) as? EntryCell ?? EntryCell(frame: .zero)
        cell.identifier = reuse
        configure(cell, row, column)
        return cell
    }

    private func configure(_ cell: EntryCell, _ row: Int, _ col: Int) {
        let field = cell.entry
        if field === editor { return }
        let isLabel = col.isMultiple(of: 2)
        let text = col < 0 ? String(row + 1) : displayed[row][col]
        field.stringValue = text
        field.placeholderString = nil
        field.alignment = col < 0 ? .center : (isLabel ? .left : .right)
        field.textColor = col < 0 ? .secondaryLabelColor : .labelColor
        field.font = .monospacedDigitSystemFont(ofSize: col < 0 ? 11 : 13,
                                                weight: row == 0 ? .semibold : .regular)
        field.setAccessibilityLabel(col < 0 ? "Row \(row + 1)" : columnLetters(col) + String(row + 1))
        cell.toolTip = nil
        if row == 0 && isLabel {
            let color = parseColor(text)
            let well = cell.colorWell()
            well.tag = col
            well.target = self
            well.action = #selector(pickColor(_:))
            if !well.isActive { well.color = color ?? .systemGray }
            if color == nil { field.textColor = .systemRed }
            cell.toolTip = "Pick a colour or enter a name, #RRGGBB or R,G,B"
        } else {
            cell.removeWell()
            if isLabel && row <= lastLevels[col / 2] {
                let i = row - 1
                if i == 0 { field.placeholderString = "RC" }
                else if row == lastLevels[col / 2] { field.placeholderString = "PC" }
                else { field.placeholderString = i.isMultiple(of: 2) ? "I\(i / 2)" : "TS\((i + 1) / 2)" }
                cell.toolTip = "Leave empty to use the automatic state name"
            }
        }
        mark(cell, row, col)
    }

    private func mark(_ cell: EntryCell, _ row: Int, _ col: Int) {
        cell.mark(selected: rowsSelected.contains(row) && columnsSelected.contains(col),
                  current: cursor == Position(row: row, column: col))
    }

    private func refreshVisibleCells(selectionOnly: Bool = false) {
        let visible = rows(in: visibleRect)
        guard visible.length > 0 else { return }
        let columns = columnIndexes(in: visibleRect)
        for r in visible.location..<min(NSMaxRange(visible), displayed.count) {
            for c in columns {
                if let cell = view(atColumn: c, row: r, makeIfNecessary: false) as? EntryCell {
                    if selectionOnly { mark(cell, r, c - 1) }
                    else { configure(cell, r, c - 1) }
                }
            }
        }
    }

    private func parseColor(_ raw: String) -> NSColor? {
        var name = raw.trimmingCharacters(in: .whitespaces).lowercased()
        var parts = grid?.palette[name] ?? []
        if name.count == 7, name.hasPrefix("#"), let hex = Int(name.dropFirst(), radix: 16) {
            parts = [hex >> 16, (hex >> 8) & 255, hex & 255]
        } else if parts.isEmpty {
            if name.hasPrefix("rgb(") && name.hasSuffix(")") {
                name = String(name.dropFirst(4).dropLast())
            }
            let values = name.components(separatedBy: ",")
            guard values.count == 3 else { return nil }
            parts = values.compactMap { Int($0.trimmingCharacters(in: .whitespaces)) }
        }
        guard parts.count == 3, parts.allSatisfy({ (0...255).contains($0) }) else { return nil }
        return NSColor(srgbRed: CGFloat(parts[0]) / 255, green: CGFloat(parts[1]) / 255,
                       blue: CGFloat(parts[2]) / 255, alpha: 1)
    }

    @objc private func pickColor(_ well: NSColorWell) {
        guard well.tag >= 0, well.tag < widthInCells, let rgb = well.color.usingColorSpace(.sRGB) else { return }
        let parts = [rgb.redComponent, rgb.greenComponent, rgb.blueComponent].map { Int(($0 * 255).rounded()) }
        displayed[0][well.tag] = String(format: "#%02X%02X%02X", parts[0], parts[1], parts[2])
        grid?.cells = displayed
        refreshVisibleCells()
    }

    // MARK: Cell selection and navigation

    private func clamped(_ p: Position) -> Position {
        Position(row: max(0, min(p.row, displayed.count - 1)),
                 column: max(0, min(p.column, widthInCells - 1)))
    }

    private func select(_ p: Position, extending: Bool = false) {
        cursor = clamped(p)
        if !extending { anchor = cursor }
        scrollRowToVisible(cursor.row)
        scrollColumnToVisible(cursor.column + 1)
        refreshVisibleCells(selectionOnly: true)
    }

    private func move(_ dr: Int, _ dc: Int, extending: Bool = false) {
        select(Position(row: cursor.row + dr, column: cursor.column + dc), extending: extending)
    }

    private func position(_ event: NSEvent) -> Position? {
        let point = convert(event.locationInWindow, from: nil)
        let row = row(at: point), column = column(at: point)
        guard row >= 0, column >= 0 else { return nil }
        return Position(row: row, column: column - 1)
    }

    override func hitTest(_ point: NSPoint) -> NSView? {
        guard let hit = super.hitTest(point) else { return nil }
        var target: NSView? = hit
        while let view = target, view !== self {
            if view is NSColorWell || view === editor || view is NSTextView { return hit }
            target = view.superview
        }
        return self
    }

    override func mouseDown(with event: NSEvent) {
        window?.makeFirstResponder(self)
        guard let p = position(event) else { return }
        if p.column == -1 {
            anchor = Position(row: p.row, column: 0)
            select(Position(row: p.row, column: widthInCells - 1), extending: true)
        } else {
            select(p, extending: event.modifierFlags.contains(.shift))
            if event.clickCount == 2 { startEditing() }
        }
    }

    override func mouseDragged(with event: NSEvent) {
        _ = autoscroll(with: event)
        if let p = position(event) { select(p, extending: true) }
    }

    override func keyDown(with event: NSEvent) {
        let shift = event.modifierFlags.contains(.shift)
        switch event.keyCode {
        case 123: move(0, -1, extending: shift)
        case 124: move(0, 1, extending: shift)
        case 125: move(1, 0, extending: shift)
        case 126: move(-1, 0, extending: shift)
        case 48: move(0, shift ? -1 : 1)
        case 36, 76: startEditing()
        case 51, 117: clearSelection(nil)
        case 53: select(cursor)
        default:
            if event.modifierFlags.intersection([.command, .control, .function]).isEmpty,
               let text = event.characters, !text.isEmpty {
                startEditing(replacingWith: text)
            } else {
                super.keyDown(with: event)
            }
        }
    }

    // MARK: Field editor

    private func startEditing(replacingWith text: String? = nil) {
        select(cursor)
        guard let cell = view(atColumn: cursor.column + 1, row: cursor.row, makeIfNecessary: true)
                as? EntryCell else { return }
        let field = cell.entry
        beforeEdit = field.stringValue
        editor = field
        field.isEditable = true
        field.delegate = self
        field.selectText(nil)
        if let text, let textView = field.currentEditor() as? NSTextView {
            textView.insertText(text, replacementRange: textView.selectedRange())
        }
    }

    func controlTextDidChange(_ obj: Notification) {
        guard let field = editor else { return }
        displayed[cursor.row][cursor.column] = field.stringValue
        grid?.cells = displayed
    }

    func controlTextDidEndEditing(_ obj: Notification) {
        guard let field = editor else { return }
        editor = nil
        field.isEditable = false
        field.isSelectable = false
        field.delegate = nil
        if !cursor.column.isMultiple(of: 2) {
            lastLevels[cursor.column / 2] = displayed.lastIndex {
                !$0[cursor.column].trimmingCharacters(in: .whitespaces).isEmpty
            } ?? 0
        }
        refreshVisibleCells()
    }

    func control(_ control: NSControl, textView: NSTextView, doCommandBy command: Selector) -> Bool {
        switch command {
        case #selector(NSResponder.insertNewline(_:)):
            window?.makeFirstResponder(self)
            if cursor.row == displayed.count - 1 {
                replace(displayed + [Array(repeating: "", count: widthInCells)])
            }
            move(1, 0)
        case #selector(NSResponder.insertTab(_:)), #selector(NSResponder.insertBacktab(_:)):
            window?.makeFirstResponder(self)
            move(0, command == #selector(NSResponder.insertTab(_:)) ? 1 : -1)
        case #selector(NSResponder.cancelOperation(_:)):
            displayed[cursor.row][cursor.column] = beforeEdit
            grid?.cells = displayed
            window?.makeFirstResponder(self)
        default: return false
        }
        return true
    }

    // MARK: Clipboard and context menu

    override func selectAll(_ sender: Any?) {
        anchor = Position(row: 0, column: 0)
        cursor = Position(row: displayed.count - 1, column: widthInCells - 1)
        refreshVisibleCells(selectionOnly: true)
    }

    @objc func copy(_ sender: Any?) {
        let body = rowsSelected.map { displayed[$0][columnsSelected].joined(separator: "\t") }
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(body.joined(separator: "\n"), forType: .string)
    }

    @objc func cut(_ sender: Any?) {
        copy(sender)
        clearSelection(sender)
    }

    @objc func paste(_ sender: Any?) {
        guard let raw = NSPasteboard.general.string(forType: .string) else { return }
        var lines = raw.replacingOccurrences(of: "\r\n", with: "\n")
            .replacingOccurrences(of: "\r", with: "\n").components(separatedBy: "\n")
        if lines.count > 1, lines.last == "" { lines.removeLast() }
        let block = lines.map { $0.components(separatedBy: "\t") }
        let first = Position(row: rowsSelected.lowerBound, column: columnsSelected.lowerBound)
        let end = Position(row: first.row + block.count - 1,
                           column: first.column + (block.map(\.count).max() ?? 1) - 1)
        var data = displayed
        while data[0].count <= end.column { Worksheet.appendPath(to: &data) }
        while data.count <= end.row { data.append(Array(repeating: "", count: data[0].count)) }
        for (r, line) in block.enumerated() {
            for (c, value) in line.enumerated() { data[first.row + r][first.column + c] = value }
        }
        anchor = first
        cursor = end
        replace(data)
    }

    @objc private func clearSelection(_ sender: Any?) {
        var data = displayed
        for row in rowsSelected {
            for col in columnsSelected { data[row][col] = "" }
        }
        replace(data)
    }

    @objc private func removeRows(_ sender: Any?) {
        var data = displayed
        data.removeSubrange(rowsSelected)
        replace(data)
    }

    @objc private func insertRow(_ sender: Any?) {
        var data = displayed
        data.insert(Array(repeating: "", count: widthInCells), at: rowsSelected.lowerBound)
        replace(data)
    }

    @objc private func removePath(_ sender: Any?) {
        let start = (cursor.column / 2) * 2
        var data = displayed
        for row in data.indices { data[row].removeSubrange(start...start + 1) }
        // Keep generated path titles aligned with the plot's zero-based subscripts.
        for col in stride(from: start + 1, to: data[0].count, by: 2) {
            if data[0][col] == "Path \(col / 2 + 1)" { data[0][col] = "Path \(col / 2)" }
        }
        replace(data)
    }

    override func menu(for event: NSEvent) -> NSMenu? {
        guard let p = position(event) else { return nil }
        window?.makeFirstResponder(self)
        if !rowsSelected.contains(p.row) || !columnsSelected.contains(p.column) { select(p) }
        let menu = NSMenu()
        func add(_ title: String, _ action: Selector) {
            menu.addItem(withTitle: title, action: action, keyEquivalent: "").target = self
        }
        add("Cut", #selector(cut(_:)))
        add("Copy", #selector(copy(_:)))
        add("Paste", #selector(paste(_:)))
        add("Clear Cells", #selector(clearSelection(_:)))
        if rowsSelected.lowerBound > 1 {
            add("Insert Row Above", #selector(insertRow(_:)))
            add("Delete Selected Rows", #selector(removeRows(_:)))
        }
        if widthInCells > 2 {
            add("Delete Path \(cursor.column / 2)", #selector(removePath(_:)))
        }
        return menu
    }
}

private final class EntryCell: NSTableCellView {
    let entry = NSTextField(labelWithString: "")
    private var well: NSColorWell?
    private var selected = false
    private var current = false

    override init(frame: NSRect) {
        super.init(frame: frame)
        textField = entry
        entry.usesSingleLineMode = true
        entry.lineBreakMode = .byTruncatingTail
        addSubview(entry)
    }

    required init?(coder: NSCoder) { fatalError("Programmatic grid cell") }

    func mark(selected: Bool, current: Bool) {
        guard selected != self.selected || current != self.current else { return }
        self.selected = selected
        self.current = current
        needsDisplay = true
    }

    func colorWell() -> NSColorWell {
        if let well { return well }
        let button = NSColorWell()
        button.colorWellStyle = .minimal
        addSubview(button)
        well = button
        needsLayout = true
        return button
    }

    func removeWell() {
        guard let well else { return }
        well.deactivate()
        well.removeFromSuperview()
        self.well = nil
        needsLayout = true
    }

    override func layout() {
        super.layout()
        well?.frame = NSRect(x: 7, y: bounds.midY - 10, width: 21, height: 20)
        let offset: CGFloat = well == nil ? 7 : 34
        let height = entry.intrinsicContentSize.height
        entry.frame = NSRect(x: offset, y: (bounds.height - height) / 2,
                             width: max(1, bounds.width - offset - 7), height: height)
    }

    override func draw(_ dirtyRect: NSRect) {
        super.draw(dirtyRect)
        if selected {
            NSColor.controlAccentColor.withAlphaComponent(0.13).setFill()
            bounds.fill()
        }
        if current {
            NSColor.controlAccentColor.setStroke()
            let path = NSBezierPath(rect: bounds.insetBy(dx: 1, dy: 1))
            path.lineWidth = 2
            path.stroke()
        }
    }
}
