import SwiftUI

struct PlotSettingsView: View {
    @Environment(\.dismiss) private var dismiss
    @Binding var settings: PlotSettings
    @State private var draft: PlotSettings

    init(settings: Binding<PlotSettings>) {
        _settings = settings
        _draft = State(initialValue: settings.wrappedValue)
    }

    private var valid: Bool {
        (draft.width == 0 || (5...200).contains(draft.width)) &&
        (5...100).contains(draft.height) &&
        (6...24).contains(draft.font) &&
        (0.1...12).contains(draft.line) &&
        (draft.ymin ?? -.infinity) < (draft.ymax ?? .infinity)
    }

    var body: some View {
        VStack {
            Text("Plot Settings").font(.title2.bold()).padding(.top)
            Form {
                Section("Figure") {
                    TextField("Width in cm (0 for auto)", value: $draft.width, format: .number)
                    TextField("Height in cm", value: $draft.height, format: .number)
                    TextField("Font size in pt", value: $draft.font, format: .number)
                    TextField("Line width in pt", value: $draft.line, format: .number)
                }
                Section("Energy axis · kcal/mol") {
                    Toggle("Set minimum", isOn: enabled($draft.ymin, default: -25))
                    if draft.ymin != nil {
                        TextField("Minimum", value: bound($draft.ymin, default: -25), format: .number)
                    }
                    Toggle("Set maximum", isOn: enabled($draft.ymax, default: 10))
                    if draft.ymax != nil {
                        TextField("Maximum", value: bound($draft.ymax, default: 10), format: .number)
                    }
                }
                Section("Annotations") {
                    Toggle("State labels", isOn: $draft.labels)
                    Toggle("Energy values", isOn: $draft.values)
                    Stepper("Decimal places: \(draft.decimals)", value: $draft.decimals, in: 0...6)
                }
            }
            .formStyle(.grouped)
            if !valid {
                Text("Use width 0 or 5–200, height 5–100, font 6–24, line 0.1–12, and minimum below maximum.")
                    .foregroundStyle(.red).font(.caption).padding(.horizontal)
            }
            HStack {
                Button("Defaults") { draft = PlotSettings() }
                Spacer()
                Button("Cancel") { dismiss() }.keyboardShortcut(.cancelAction)
                Button("Apply") { settings = draft; dismiss() }
                    .keyboardShortcut(.defaultAction).disabled(!valid)
            }.padding()
        }.frame(width: 440, height: 610)
    }

    private func enabled(_ field: Binding<Double?>, default value: Double) -> Binding<Bool> {
        Binding(get: { field.wrappedValue != nil },
                set: { field.wrappedValue = $0 ? value : nil })
    }

    private func bound(_ field: Binding<Double?>, default value: Double) -> Binding<Double> {
        Binding(get: { field.wrappedValue ?? value }, set: { field.wrappedValue = $0 })
    }
}
