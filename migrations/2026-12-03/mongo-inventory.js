const databases = ["chromatic_atlas", "Theme-Accessibility-Gen1", "Theme-Accessibility-Gen2"]
const inventory = {}
for (const name of databases) {
    const catalog = db.getSiblingDB(name)
    const hashes = catalog.runCommand({dbHash: 1})
    if (hashes.ok !== 1) {
        throw new Error("Could not hash " + name)
    }
    const entries = catalog.getCollectionInfos().sort((a, b) => a.name.localeCompare(b.name))
    inventory[name] = entries.map(entry => {
        const view = entry.type === "view"
        const collection = catalog.getCollection(entry.name)
        return {
            name: entry.name,
            type: entry.type,
            options: entry.options,
            count: view ? null : String(collection.countDocuments({})),
            hash: view ? null : hashes.collections[entry.name],
            indexes: view ? [] : collection.getIndexes().sort((a, b) => a.name.localeCompare(b.name))
        }
    })
}
print(EJSON.stringify(inventory, {relaxed: false}))
