// swift-tools-version: 5.10
import PackageDescription

let package = Package(
    name: "PlotMech",
    platforms: [.macOS(.v14)],
    targets: [
        .executableTarget(name: "PlotMech"),
        .testTarget(name: "PlotMechTests", dependencies: ["PlotMech"])
    ]
)
