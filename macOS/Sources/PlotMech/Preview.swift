import SwiftUI
import PDFKit

struct RenderedPlot {
    let source: Worksheet
    let document: PDFDocument
}

struct PlotPreview: View {
    let sheet: Worksheet
    let plot: RenderedPlot?
    let insertExample: () -> Void
    @State private var viewer = PDFView()

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Label("PDF Preview", systemImage: "doc.richtext").font(.headline)
                if let plot, plot.source != sheet {
                    Text("Run to update").font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                ControlGroup {
                    Button("Zoom Out", systemImage: "minus.magnifyingglass") { viewer.zoomOut(nil) }
                    Button("Fit Page", systemImage: "arrow.up.left.and.arrow.down.right") {
                        viewer.autoScales = true
                    }
                    Button("Zoom In", systemImage: "plus.magnifyingglass") { viewer.zoomIn(nil) }
                }
                .labelStyle(.iconOnly)
                .disabled(plot == nil)
                .controlSize(.small)
            }
            .padding(.horizontal, 12).frame(height: 40)
            Divider()
            if let plot {
                PDFCanvas(viewer: viewer, document: plot.document)
            } else {
                ContentUnavailableView {
                    Label("Free energy profile", systemImage: "chart.xyaxis.line")
                } description: {
                    Text("Enter energies beneath the reference row, then press ⌘R.")
                } actions: {
                    Button("Insert Example Sheet", action: insertExample)
                }
            }
        }
    }
}

private struct PDFCanvas: NSViewRepresentable {
    let viewer: PDFView
    let document: PDFDocument

    func makeNSView(context: Context) -> PDFView {
        viewer.displayMode = .singlePageContinuous
        viewer.displayDirection = .vertical
        return viewer
    }

    func updateNSView(_ view: PDFView, context: Context) {
        if view.document !== document {
            view.document = document
            view.autoScales = true
        }
    }
}
