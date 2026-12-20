import SwiftUI

// Small shop screen. Launch with `-bug <name>` to show a defect.
let bug = UserDefaults.standard.string(forKey: "bug") ?? ""

struct Row: View {
    let name: String
    let price: String
    @State var followed: Bool

    var body: some View {
        HStack {
            Text(name)
            Spacer()
            Text(name == "Lampe" && bug == "price-text" ? "94 €" : price)
                .foregroundStyle(name == "Lampe" && bug == "price-color" ? .red : .primary)
                .accessibilityIdentifier("price")
            Toggle("Suivre \(name)", isOn: $followed).labelsHidden()
        }
    }
}

struct Shop: View {
    @State private var query = ""
    static let products = [("Lampe", "49 €"), ("Chaise", "89 €"), ("Table", "199 €"), ("Tapis", "75 €"), ("Miroir", "60 €"),
                           ("Vase", "25 €"), ("Horloge", "45 €"), ("Plante", "15 €"), ("Cadre", "20 €"), ("Coussin", "18 €"),
                           ("Rideau", "55 €"), ("Bougie", "9 €")]
    var rows: [(String, String)] { Self.products.filter { !(bug == "row-missing" && $0.0 == "Chaise") } }

    var body: some View {
        VStack(spacing: 12) {
            HStack {
                Text("Boutique").font(.title.bold()).accessibilityIdentifier("title")
                Spacer()
                Button {} label: {
                    Image(systemName: bug == "icon-changed" ? "xmark" : "line.3.horizontal")
                        .font(.title2)
                        .foregroundStyle(bug == "icon-color" ? Color.red : .primary)
                        .opacity(bug == "icon-missing" ? 0 : 1)
                        .frame(width: 44, height: 44)
                }.accessibilityLabel("Menu").accessibilityIdentifier("menu")
            }
            TextField("Rechercher", text: $query).textFieldStyle(.roundedBorder).accessibilityIdentifier("search")
            ScrollView {
                VStack(spacing: 18) {
                    ForEach(rows, id: \.0) { Row(name: $0.0, price: $0.1, followed: $0.0 == "Lampe") }
                }
            }.accessibilityIdentifier("list")
            if bug != "button-missing" {
                Button {} label: {
                    Text(bug == "button-text" ? "Valider" : "Payer").font(.headline).frame(maxWidth: .infinity, minHeight: 50)
                        .foregroundStyle(bug == "button-text-color" ? .black : .white)
                        .background(bug == "button-color" ? Color(red: 0, green: 0.4, blue: 1) : Color(red: 0, green: 0.33, blue: 1))
                        .clipShape(RoundedRectangle(cornerRadius: bug == "button-shape" ? 0 : 12))
                }
                .accessibilityIdentifier("pay")
                .overlay { if bug == "button-veil" { Color.white.opacity(0.5).allowsHitTesting(false) } }
                .offset(x: bug == "button-cut" ? 60 : 0)
            }
        }
        .padding(.horizontal, 16)
        .preferredColorScheme(.light)
    }
}

@main struct DemoApp: App {
    var body: some Scene { WindowGroup { Shop() } }
}
