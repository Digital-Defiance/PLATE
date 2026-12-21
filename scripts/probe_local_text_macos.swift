// Optional diagnostic only; not called by the PLATE pipeline or test suite.
// swift scripts/probe_local_text_macos.swift IMAGE > result.json
import Foundation
import Vision

if CommandLine.arguments.count != 2 {
    fputs("Usage: swift scripts/probe_local_text_macos.swift IMAGE\n", stderr)
    exit(2)
}

do {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = false
    request.recognitionLanguages = ["en-US"]
    let url = URL(fileURLWithPath: CommandLine.arguments[1])
    try VNImageRequestHandler(url: url, options: [:]).perform([request])
    let rows = (request.results ?? []).compactMap { observation -> [String: Any]? in
        guard let candidate = observation.topCandidates(1).first else { return nil }
        let box = observation.boundingBox
        return ["text": candidate.string, "confidence": candidate.confidence,
                "bounds_normalized_bottom_left": [box.minX, box.minY, box.width, box.height]]
    }
    let result: [String: Any] = ["backend": "macOS Vision", "language_correction": false,
                                "system": ProcessInfo.processInfo.operatingSystemVersionString,
                                "regions": rows]
    let data = try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys])
    print(String(data: data, encoding: .utf8)!)
} catch {
    fputs("Local OCR failed: \(error)\n", stderr)
    exit(1)
}
