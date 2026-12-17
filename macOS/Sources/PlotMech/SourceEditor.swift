import SwiftUI

struct SourceEditor: View {
    @Binding var sheet: Worksheet
    @State private var preview = ""
    @State private var failure: String?
    @State private var waiting = false
    @State private var confirmReset = false
    @State private var confirmRelink = false

    // Keep regeneration separate from manual typing so incomplete LaTeX stays editable.
    private struct Input: Equatable {
        let cells: [[String]]
        let settings: PlotSettings
        let mode: SourceMode
    }

    private var code: String {
        switch sheet.mode {
        case .manual:
            return sheet.source
        case .generated:
            return preview
        case .linked:
            guard let old = Self.dataRange(sheet.source), let new = Self.dataRange(preview) else {
                return sheet.source
            }
            return sheet.source.replacingCharacters(in: old, with: preview[new])
        }
    }

    private static func dataRange(_ text: String) -> Range<String.Index>? {
        guard let start = text.range(of: "% BEGIN PLOTMECH DATA"),
              let end = text.range(of: "% END PLOTMECH DATA"), start.upperBound <= end.lowerBound
        else { return nil }
        return start.lowerBound..<end.upperBound
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack {
                Text("LaTeX").font(.headline)
                if waiting { ProgressView().controlSize(.small) }
                Spacer()
                Picker("Mode", selection: Binding(get: { sheet.mode }, set: selectMode)) {
                    Text("Generated").tag(SourceMode.generated)
                    Text("Linked").tag(SourceMode.linked)
                    Text("Manual").tag(SourceMode.manual)
                }
                .labelsHidden()
                .pickerStyle(.segmented)
                .fixedSize()
                .disabled(waiting)
            }
            .padding(10)
            Group {
                switch sheet.mode {
                case .generated: Text("Choose Linked to edit the template, or Manual to edit all source.")
                case .linked: Text("The sheet updates the marked data block. Edit outside it or switch to Manual.")
                case .manual: Text("Detached from this sheet. Run uses only the code below.")
                }
            }
            .font(.caption).foregroundStyle(.secondary).padding(.horizontal, 10).padding(.bottom, 8)
            if let failure {
                Text(failure).foregroundStyle(.red).font(.caption).padding(.horizontal, 10).padding(.bottom, 8)
            }
            Divider()
            CodeView(text: code, mode: sheet.mode, onChange: { sheet.source = $0 })
        }
        .task(id: Input(cells: sheet.cells, settings: sheet.settings, mode: sheet.mode)) {
            failure = nil
            guard sheet.mode != .manual else {
                waiting = false
                return
            }
            waiting = true
            do {
                try await Task.sleep(for: .milliseconds(200))
                let result = try await Engine.source(for: sheet)
                try Task.checkCancellation()
                preview = result
            } catch {
                guard !Task.isCancelled else { return }
                failure = error.localizedDescription
                preview = ""
            }
            waiting = false
        }
        .alert("Replace custom LaTeX?", isPresented: $confirmReset) {
            Button("Cancel", role: .cancel) {}
            Button("Regenerate", role: .destructive) {
                var replacement = sheet
                replacement.mode = .generated
                replacement.source = ""
                sheet = replacement
                preview = ""
            }
        } message: { Text("This restores the default template for this sheet.") }
        .alert("Reconnect to the sheet?", isPresented: $confirmRelink) {
            Button("Cancel", role: .cancel) {}
            Button("Replace Data", role: .destructive) { sheet.mode = .linked }
        } message: { Text("The sheet will replace manual edits inside the marked data section.") }
    }

    private func selectMode(_ mode: SourceMode) {
        guard mode != sheet.mode else { return }
        if mode == .generated { confirmReset = true; return }
        let source = code
        if mode == .linked && Self.dataRange(source) == nil {
            failure = "Linked mode requires both data markers. Regenerate to restore them."
            return
        }
        if mode == .linked && sheet.mode == .manual {
            confirmRelink = true
            return
        }
        var updated = sheet
        updated.source = source
        updated.mode = mode
        sheet = updated
    }
}

// NSTextView avoids smart quotes and dash substitutions that alter LaTeX input.
private struct CodeView: NSViewRepresentable {
    let text: String
    let mode: SourceMode
    let onChange: (String) -> Void

    func makeCoordinator() -> Coordinator { Coordinator(owner: self) }

    func makeNSView(context: Context) -> NSScrollView {
        let scroll = NSTextView.scrollableTextView()
        guard let editor = scroll.documentView as? NSTextView else { return scroll }
        editor.isRichText = false
        editor.font = .monospacedSystemFont(ofSize: 12, weight: .regular)
        editor.textContainerInset = NSSize(width: 8, height: 8)
        editor.isAutomaticQuoteSubstitutionEnabled = false
        editor.isAutomaticDashSubstitutionEnabled = false
        editor.isAutomaticTextReplacementEnabled = false
        editor.isAutomaticSpellingCorrectionEnabled = false
        editor.isContinuousSpellCheckingEnabled = false
        editor.delegate = context.coordinator
        return scroll
    }

    func updateNSView(_ scroll: NSScrollView, context: Context) {
        context.coordinator.owner = self
        guard let editor = scroll.documentView as? NSTextView else { return }
        editor.isEditable = mode != .generated
        editor.isSelectable = true
        if editor.string != text {
            let position = min(editor.selectedRange().location, text.utf16.count)
            editor.string = text
            editor.setSelectedRange(NSRange(location: position, length: 0))
        }
    }

    final class Coordinator: NSObject, NSTextViewDelegate {
        var owner: CodeView
        init(owner: CodeView) { self.owner = owner }

        func textDidChange(_ notification: Notification) {
            if let editor = notification.object as? NSTextView { owner.onChange(editor.string) }
        }

        func textView(_ textView: NSTextView, shouldChangeTextIn affectedCharRange: NSRange,
                      replacementString: String?) -> Bool {
            guard owner.mode == .linked else { return true }
            let source = textView.string as NSString
            let begin = source.range(of: "% BEGIN PLOTMECH DATA")
            let end = source.range(of: "% END PLOTMECH DATA")
            guard begin.location != NSNotFound, end.location != NSNotFound else { return true }
            return NSMaxRange(affectedCharRange) < begin.location || affectedCharRange.location > NSMaxRange(end)
        }
    }
}
