import HomejamCore
import SwiftUI

/// One line over the whole width. Text that is too long for it runs through, so that all of it can be read.
/// Give it an `id` that changes with the text: every text begins with its first letter.
struct RunningText: View {
    let text: String
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var line: CGFloat = 0
    @State private var place: CGFloat = 0
    @State private var start = Date.now

    init(_ text: String) { self.text = text }

    var body: some View {
        let marquee = Marquee(line: line, place: place)
        let runs = marquee.runs && !reduceMotion
        // Keeps the place and is read by VoiceOver; with less motion it is cut off instead.
        Text(verbatim: text)
            .foregroundStyle(runs ? AnyShapeStyle(.clear) : AnyShapeStyle(.foreground))
            .frame(maxWidth: .infinity, alignment: .leading)
            .onGeometryChange(for: CGFloat.self) { $0.size.width } action: { place = $0 }
            .background(alignment: .leading) {
                Text(verbatim: text).fixedSize().hidden()
                    .onGeometryChange(for: CGFloat.self) { $0.size.width } action: { line = $0 }
            }
            .overlay(alignment: .leading) {
                if runs {
                    TimelineView(.animation) { context in
                        let shift = marquee.shift(after: context.date.timeIntervalSince(start))
                        HStack(spacing: Marquee.gap) {
                            Text(verbatim: text)
                            Text(verbatim: text)
                        }
                        .fixedSize()
                        .offset(x: -shift)
                        .frame(width: place, alignment: .leading)
                        .mask { edges(startFade: marquee.startFade(shift: shift)) }
                    }
                    .accessibilityHidden(true)
                    .allowsHitTesting(false)
                }
            }
            .lineLimit(1)
    }

    private func edges(startFade: Double) -> some View {
        HStack(spacing: 0) {
            LinearGradient(colors: [.black.opacity(1 - startFade), .black], startPoint: .leading, endPoint: .trailing).frame(width: 16)
            Color.black
            LinearGradient(colors: [.black, .clear], startPoint: .leading, endPoint: .trailing).frame(width: 16)
        }
    }
}
