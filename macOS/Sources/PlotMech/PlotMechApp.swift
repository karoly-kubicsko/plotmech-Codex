import SwiftUI
import PDFKit
import UniformTypeIdentifiers

@main
struct PlotMechApp: App {
    var body: some Scene {
        DocumentGroup(newDocument: Workbook()) { file in
            Workspace(book: file.$document)
        }
        .defaultSize(width: 1240, height: 760)
    }
}

private struct Workspace: View {
    @Binding var book: Workbook
    @State private var activeID: UUID?
    @State private var plots: [UUID: RenderedPlot] = [:]
    @State private var showSource = false
    @State private var showSettings = false
    @State private var busy = false
    @State private var message = ""
    @State private var error: String?
    @State private var renameTarget: Worksheet?
    @State private var deleteTarget: Worksheet?

    private var active: Worksheet {
        book.sheets.first { $0.id == activeID } ?? book.sheets[0]
    }

    // AppKit may commit an edit while a tab is switching or being removed.
    // Bind to identity instead of whichever index is currently selected.
    private func binding(for item: Worksheet) -> Binding<Worksheet> {
        Binding(get: { book.sheets.first { $0.id == item.id } ?? item }, set: { updated in
            guard let index = book.sheets.firstIndex(where: { $0.id == item.id }) else { return }
            book.sheets[index] = updated
        })
    }

    var body: some View {
        let sheet = binding(for: active)
        VStack(spacing: 0) {
            HSplitView {
                VStack(spacing: 0) {
                    HStack {
                        Label("Energy levels", systemImage: "tablecells").font(.headline)
                        Spacer()
                        Text("ΔG · kcal/mol").foregroundStyle(.secondary)
                        Button("Plot Settings", systemImage: "slider.horizontal.3") {
                            commit()
                            showSettings = true
                        }.labelStyle(.iconOnly).help("Plot Settings")
                    }
                    .padding(.horizontal, 12).frame(height: 40)
                    Divider()
                    SheetGrid(cells: sheet.cells, palette: Workbook.palette).id(active.id)
                    Divider()
                    sheetTabs
                }.frame(minWidth: 350, idealWidth: 560)
                VSplitView {
                    PlotPreview(sheet: active, plot: plots[active.id], insertExample: insertExample)
                        .frame(minHeight: 200)
                    if showSource {
                        SourceEditor(sheet: sheet).id(active.id)
                            .frame(minHeight: 180, idealHeight: 310)
                    }
                }.frame(minWidth: 420)
            }
            Divider()
            HStack(spacing: 8) {
                if busy { ProgressView().controlSize(.small) }
                if let error {
                    Button("Show Error", systemImage: "exclamationmark.triangle") { displayError(error) }
                        .buttonStyle(.link)
                    Text(error).lineLimit(1).truncationMode(.tail)
                } else if busy || !message.isEmpty {
                    Text(message).lineLimit(1)
                } else {
                    Text("Row 1 sets colours and path names. Leave state labels blank for automatic numbering.")
                }
                Spacer()
                Text(active.mode.rawValue.capitalized + " LaTeX")
            }
            .font(.caption).foregroundStyle(.secondary).padding(.horizontal, 12).frame(height: 28)
        }
        .frame(minWidth: 860, minHeight: 510)
        .toolbar { actions }
        .sheet(isPresented: $showSettings) { PlotSettingsView(settings: sheet.settings) }
        .sheet(item: $renameTarget) { item in
            RenameSheet(name: item.name, existing: book.sheets.filter { $0.id != item.id }.map(\.name)) {
                binding(for: item).wrappedValue.name = $0
            }
        }
        .alert("Delete \(deleteTarget?.name ?? "sheet")?", isPresented: Binding(
            get: { deleteTarget != nil }, set: { if !$0 { deleteTarget = nil } }
        ), presenting: deleteTarget) { target in
            Button("Cancel", role: .cancel) {}
            Button("Delete", role: .destructive) {
                guard book.sheets.count > 1 else { return }
                book.sheets.removeAll { $0.id == target.id }
                plots.removeValue(forKey: target.id)
            }
        }
    }

    @ToolbarContentBuilder private var actions: some ToolbarContent {
        ToolbarItemGroup(placement: .navigation) {
            Button("New", systemImage: "doc.badge.plus") {
                NSDocumentController.shared.newDocument(nil)
            }.help("New workbook")
            Button("Open", systemImage: "folder") {
                NSDocumentController.shared.openDocument(nil)
            }.help("Open workbook")
            Button("Save", systemImage: "square.and.arrow.down") {
                commit()
                NSApp.sendAction(#selector(NSDocument.save(_:)), to: nil, from: nil)
            }.help("Save workbook")
        }
        ToolbarItemGroup(placement: .primaryAction) {
            Button("Add Path", systemImage: "plus.rectangle.on.rectangle") {
                commit()
                var updated = active
                updated.addPath()
                binding(for: active).wrappedValue = updated
            }.help("Add path")
            Button("Add Row", systemImage: "rectangle.stack.badge.plus") {
                commit()
                binding(for: active).wrappedValue.cells.append(Array(repeating: "", count: active.cells[0].count))
            }.help("Add row")
        }
        if #available(macOS 26.0, *) {
            ToolbarSpacer(.fixed, placement: .primaryAction)
        }
        ToolbarItem(placement: .primaryAction) {
            Toggle("LaTeX", systemImage: "chevron.left.forwardslash.chevron.right", isOn: $showSource)
                .help("Show or hide LaTeX")
        }
        ToolbarItem(placement: .primaryAction) {
            if #available(macOS 26.0, *) {
                runButton.buttonStyle(.glassProminent)
            } else {
                runButton.buttonStyle(.borderedProminent)
            }
        }
        ToolbarItem(placement: .primaryAction) {
            Menu("Export", systemImage: "square.and.arrow.up") {
                Button("Export PDF…") { export(extension: "pdf") }
                Button("Export LaTeX…") { export(extension: "tex") }
                Divider()
                Button("Export All Sheets as PDFs…", action: exportAll)
            }.disabled(busy)
        }
    }

    private var runButton: some View {
        Button("Run", systemImage: "play.fill") {
            commit()
            render([active])
        }
        .keyboardShortcut("r", modifiers: .command)
        .labelStyle(.titleAndIcon)
        .disabled(busy)
        .help("Compile this sheet (⌘R)")
    }

    private var sheetTabs: some View {
        HStack(spacing: 6) {
            Button("New Sheet", systemImage: "plus") {
                append(Worksheet(name: "Sheet \(book.sheets.count + 1)"))
            }.help("New sheet").labelStyle(.iconOnly)
            ScrollViewReader { reader in
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack {
                        ForEach(book.sheets) { item in
                            Button(item.name) {
                                commit()
                                activeID = item.id
                                if !busy { message = ""; error = nil }
                            }
                            .buttonStyle(.bordered)
                            .tint(item.id == active.id ? Color.accentColor : Color.secondary)
                            .id(item.id)
                            .contextMenu { sheetCommands(item) }
                        }
                    }
                }
                .onChange(of: active.id) { _, id in reader.scrollTo(id) }
            }
            Menu {
                sheetCommands(active)
                Divider()
                Button("Insert Example Sheet", action: insertExample)
            } label: { Image(systemName: "ellipsis.circle") }
            .menuStyle(.borderlessButton).fixedSize().help("Sheet options")
        }.padding(.horizontal, 8).frame(height: 40)
    }

    @ViewBuilder private func sheetCommands(_ item: Worksheet) -> some View {
        Button("Rename…") { commit(); renameTarget = item }
        Button("Duplicate") { append(binding(for: item).wrappedValue) }
        Button("Delete…", role: .destructive) { commit(); deleteTarget = item }
            .disabled(book.sheets.count < 2)
    }

    private func commit() { NSApp.keyWindow?.makeFirstResponder(nil) }

    private func append(_ item: Worksheet) {
        commit()
        var newSheet = item
        newSheet.id = UUID()
        var suffix = 2
        while book.sheets.contains(where: { $0.name == newSheet.name }) {
            newSheet.name = "\(item.name) \(suffix)"
            suffix += 1
        }
        book.sheets.append(newSheet)
        activeID = newSheet.id
    }

    private func insertExample() {
        do { append(try Workbook.reference()) }
        catch { displayError(error.localizedDescription) }
    }

    private func displayError(_ text: String) {
        let alert = NSAlert()
        alert.alertStyle = .warning
        alert.messageText = "PlotMech"
        alert.informativeText = String(text.prefix(2200))
        alert.runModal()
    }

    private func export(extension ext: String) {
        commit()
        let panel = NSSavePanel()
        if let type = UTType(filenameExtension: ext) { panel.allowedContentTypes = [type] }
        panel.nameFieldStringValue = "\(safeName(active.name)).\(ext)"
        guard panel.runModal() == .OK, let url = panel.url else { return }
        render([active], output: url, latexOnly: ext == "tex")
    }

    private func exportAll() {
        commit()
        let panel = NSOpenPanel()
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.canCreateDirectories = true
        panel.prompt = "Export PDFs"
        guard panel.runModal() == .OK, let folder = panel.url else { return }
        render(book.sheets, folder: folder)
    }

    private func safeName(_ name: String) -> String {
        name.components(separatedBy: CharacterSet(charactersIn: "/:")).joined(separator: "-")
    }

    private func render(_ sheets: [Worksheet], output: URL? = nil, folder: URL? = nil, latexOnly: Bool = false) {
        busy = true
        error = nil
        Task { @MainActor in
            defer { busy = false }
            for item in sheets {
                message = "\(latexOnly ? "Generating" : "Compiling") \(item.name)…"
                do {
                    if latexOnly, let output {
                        let source = try await Engine.source(for: item)
                        try source.write(to: output, atomically: true, encoding: .utf8)
                    } else {
                        let data = try await Engine.compile(item)
                        guard let document = PDFDocument(data: data), document.pageCount > 0 else {
                            throw PlotError("The LaTeX engine returned an unreadable PDF.")
                        }
                        plots[item.id] = RenderedPlot(source: item, document: document)
                        if let folder {
                            var target = folder.appendingPathComponent("\(safeName(item.name)).pdf")
                            var number = 2
                            while FileManager.default.fileExists(atPath: target.path) {
                                target = folder.appendingPathComponent("\(safeName(item.name)) \(number).pdf")
                                number += 1
                            }
                            try data.write(to: target, options: .withoutOverwriting)
                        } else if let output {
                            try data.write(to: output, options: .atomic)
                        }
                    }
                } catch {
                    self.error = "\(item.name) — \(error.localizedDescription)"
                    message = ""
                    return
                }
            }
            if folder != nil { message = "Exported \(sheets.count) PDF files" }
            else if let output { message = "Saved \(output.lastPathComponent)" }
            else { message = "Compiled \(sheets[0].name)" }
        }
    }
}

private struct RenameSheet: View {
    @Environment(\.dismiss) private var dismiss
    @State var name: String
    let existing: [String]
    let apply: (String) -> Void

    var body: some View {
        let trimmed = name.trimmingCharacters(in: .whitespacesAndNewlines)
        VStack(alignment: .leading, spacing: 16) {
            Text("Rename Sheet").font(.headline)
            TextField("Sheet name", text: $name)
            HStack {
                Spacer()
                Button("Cancel") { dismiss() }.keyboardShortcut(.cancelAction)
                Button("Rename") { apply(trimmed); dismiss() }
                    .disabled(trimmed.isEmpty || existing.contains(trimmed))
                    .keyboardShortcut(.defaultAction)
            }
        }.padding().frame(width: 320)
    }
}
