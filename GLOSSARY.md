# Grocery Application Domain Language

Terms for product discovery, merchant carts, pickup locations, and the Metro monitor. They describe observations and supported actions—not guaranteed real-time data or completed purchases.

## Language

**Product**: A normalized record for one merchant item, containing the identity and details the source provides. It is distinct from a **Cart line** and is not an **Order / checkout**.
_Avoid:_ “guaranteed stock” or treating a **Product** as a **Cart line**.

**Product observation**: **Product** data returned at retrieval time. Price, sale, and availability values can be absent or change; they are not guaranteed checkout prices or stock. Any retrieval timestamp says when the app observed the data, not how long it remains current.
_Avoid:_ “guaranteed price,” “live price” as a lasting claim, or “in stock” without a time-qualified observation.

**Catalog search**: A query for matching **Product** records in a merchant catalog. Results do not confirm that an item can still be purchased. A search across merchants combines their results and may be partial.
_Avoid:_ “inventory check” or purchase confirmation.

**Cart line**: When a merchant exposes its cart contents, one **Product** paired with a quantity. It is distinct from a catalog result and does not represent an **Order / checkout**.
_Avoid:_ treating a **Product** and a **Cart line** as interchangeable.

**Store**: A merchant destination, such as Metro or Chez Duff.
_Avoid:_ using **Pickup store** to mean the merchant, or vice versa.

**Pickup store**: A physical Metro location selected for pickup. It is separate from the merchant **Store**.
_Avoid:_ treating a **Pickup store** as a merchant or as proof of a pickup order.

**Monitor snapshot**: One timestamped refresh capture of Metro favorites and purchased products, including all fetched purchased-product pages. It covers those sources only, not Metro’s full catalog or inventory.
_Avoid:_ “live catalog snapshot” or “complete inventory snapshot.”

**Monitor history**: Locally retained, timestamped price observations gathered from monitor refreshes. It is not a continuous or complete merchant price history; missing observations do not prove a price or availability change.
_Avoid:_ “complete price history” or “continuous tracking.”

**Adapter**: A merchant-specific integration for the application; supported actions vary by **Store**.
_Avoid:_ implying every merchant supports the same actions.

**Browser handoff**: For Chez Duff cart additions, a URL for the user to continue in a browser. The handoff itself does not mutate the cart.
_Avoid:_ “cart addition completed” or “purchase completed.”

**Order / checkout**: Not an application capability; the application does not place orders or complete checkout.
_Avoid:_ describing a **Catalog search**, cart request, or **Browser handoff** as a purchase.
