import CryptoKit
import Foundation
import PDFKit
import XCTest
@testable import LeafReaderApp
@testable import LeafReaderCore

final class VocabularyCompleteDocumentLanguageFixtureXCTests: XCTestCase {
    private struct Manifest: Decodable {
        struct Fixture: Decodable {
            let language: String
            let format: String
            let path: String
            let sha256: String
        }

        let fixtures: [Fixture]
    }

    func testAutomaticLanguageResolutionAcrossCompletePDFEPUBAndDOCXFixtures() throws {
        let root = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .appendingPathComponent("Fixtures/VocabularyPreparation", isDirectory: true)
        let manifest = try JSONDecoder().decode(
            Manifest.self,
            from: Data(contentsOf: root.appendingPathComponent("manifest.json"))
        )
        XCTAssertEqual(manifest.fixtures.count, 6)
        let recognizer = AppleVocabularyLanguageRecognizer.shared

        for fixture in manifest.fixtures {
            let expectedLanguage = try XCTUnwrap(VocabularyLanguageID(fixture.language))
            let url = root.appendingPathComponent(fixture.path)
            let bytes = try Data(contentsOf: url)
            let checksum = SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined()
            XCTAssertEqual(checksum, fixture.sha256, fixture.path)

            // PDF passes each page; Web-backed formats pass full plain text.
            let units: [String]
            switch fixture.format {
            case "pdf":
                let document = try XCTUnwrap(PDFDocument(url: url))
                units = (0..<document.pageCount).map { document.page(at: $0)?.string ?? "" }
            case "epub", "docx":
                let document = try WebDocumentLoader.load(url: url)
                units = [document.plainText.isEmpty
                    ? (document.plainTextLoader?() ?? "") : document.plainText]
            default:
                XCTFail("Unsupported controlled fixture format \(fixture.format)")
                continue
            }

            XCTAssertFalse(units.isEmpty, fixture.path)
            let resolution = VocabularyLanguageDetector.resolution(
                pageCount: units.count,
                pageText: { units.indices.contains($0) ? units[$0] : nil },
                recognizer: recognizer
            )
            XCTAssertEqual(resolution.languageID, expectedLanguage, fixture.path)
            if case .resolved(let resolved) = resolution {
                XCTAssertEqual(resolved.provenance, .automaticDetection, fixture.path)
            } else {
                XCTFail("Complete-document language unresolved for \(fixture.path)")
            }
        }

        let insufficient = VocabularyLanguageDetector.resolution(
            pageCount: 1,
            pageText: { _ in "Short" },
            recognizer: recognizer
        )
        XCTAssertNil(insufficient.languageID, "Short text must stay undetermined")
    }
}
