# Product identification and listing preparation

Treat the selected listing as one product and its complete set of original photos. Start from `data/input/<listing>`, including its subfolders, or explicitly confirmed loose files directly under `data/input` as a single listing. Do not include nested listings in the loose-file set. This workflow can run at any stage of photo editing. Use available tools and installed skills where they help, and keep each stage interactive.

## 1. Identify the product from the originals

Review every original photo together. Record the visible product type, manufacturer, brand, model, labels, markings, serial numbers, distinctive features, accessories, and condition. Keep observations tied to the relevant photos. If a number is unclear or a part is outside the frame, record the gap and ask for a closer photo or clarification when it affects identification or the listing.

## 2. Research the product

1. Search for exact model numbers, labels, markings, and other product identifiers from the originals.
2. Verify candidate matches using manufacturer websites, official manuals, and catalogs. Check the exact variant, especially when similar models share a name or appearance.
3. If text searches leave enough ambiguity to affect the identification, use available visual product search and compare distinctive details against candidate images. Report the limitation if visual search is unavailable.

Separate what is visible on the item, what a source verifies for the exact model, and what remains a candidate or assumption. Mark unknown details explicitly and cite the sources used to support the match.

## 3. Prepare the specification table

Choose a short list of characteristics buyers in this category will use. For example, a power tool listing may need model, voltage, included battery and charger, and visible wear. Record what this particular item includes separately from the standard package described in a catalog.

| Characteristic | Value | Evidence or status |
| --- | --- | --- |
| Buyer-relevant attribute | Observed or verified value | Photo reference, direct source link, or uncertainty |

Flag conflicting values beside the relevant characteristic. Keep individual observations about condition or accessories tied to the originals or the user's confirmation.

## 4. Confirm the identification with the user

Present the proposed identification, concise specification table, and open questions. Ask the user to confirm the identification and supply any information or photos needed to resolve consequential gaps. Wait for confirmation before proceeding.

## 5. Verify independently

Ask a separate agent to identify the product and check the key specifications from the available original photos or their observed identifiers and markings. Ask it to reach its own conclusion and return direct links to reliable sources before sharing the initial conclusion. Compare both findings, resolve discrepancies, and remove unsupported claims. If the verification changes the identification, present the revised result for user confirmation. Report when separate-agent execution is unavailable and mark the independent check as pending.

## 6. Draft descriptions

Propose three styles suited to the product, its condition, and the intended buyers. Explain the difference between the styles in one line each. Ask the user which styles they approve and how many variants they want in total, from three to five. Write the requested number of natural marketplace descriptions using supported facts and the item's actual condition. Share the variants for approval and retain the approved wording.

## 7. Research prices if requested

Ask whether the user wants price research. If they do, confirm the target country or worldwide coverage. Choose relevant marketplaces and look for same-model listings and completed sales where available. Account for condition, configuration, accessories, and availability when comparing offers.

| Comparable | Condition and configuration | Asking price or completed sale | Price and currency | Research date | Source |
| --- | --- | --- | --- | --- | --- |
| Comparable item | Relevant differences | Price type shown by the marketplace | Amount with original currency | Date checked | Direct listing or sale link |

Keep asking prices and actual sale prices distinct. If a completed listing hides the amount paid, record the sale price as unknown. Suggest a realistic selling range with its currency and explain which comparables support it.

## 8. Save the approved materials

Save `LISTING.md` in the listing's existing `data/output/<listing>` folder alongside its edited photos. Use that path if the output folder is being created for the first time. Include the verified identification, buyer-relevant specifications, source links, approved description variants, and price research when requested. Carry forward any unresolved uncertainty that matters to a buyer. The listing materials can be saved before the photo edits are ready.

<!-- selleasy-background-integration-v1 -->
## Optional background removal
Publication photo work is a separate workflow (`$se-photo-edit` and `$se-background-remove`). A labeled cutout can be an auxiliary visual aid during identification, but all facts, accessories, condition and independent verification must be checked against the originals. Do not automatically edit the photos when preparing text or researching prices.
