// modpack-lab exporter (KubeJS server script). Makes NO changes to recipes.
// Writes what the server ends up with to kubejs/lab_export/raw.json in the server folder:
//   recipes  every recipe in the recipe manager, raw JSON, mod-added types included
//   tags     every item, block and fluid tag as resolved: { item: {tag: [ids]}, block: {...}, fluid: {...} }
//   items    the whole item registry: { id: max stack size }
//   loot     every loot table as JSON: { id: table } (capture.py sorts them into block, entity, chest, ...)
// capture.py adds the meta block, derives each item's mod and tags, sorts the loot tables and rotates the file into capture/.
// The recipe and tag lines are also printed as "[LABDUMP] ..." lines; capture.py reads only those when the file was not
// written (then the snapshot has recipes and the tags the recipes use, and nothing else).
// The file name sorts last so it runs after the pack's own scripts.
// Written for KubeJS 7 (NeoForge 1.21.1). Every API call below is wrapped so one failure cannot stop the dump;
// done.methods says which way worked for each section and done.error_samples keeps the first errors. The calls for
// items, block and fluid tags and loot tables are not verified on a real server yet (CP-439).

var LAB_FILE = 'kubejs/lab_export/raw.json';
var LAB_SCHEMA = 3;

var LAB = {
  recipes: {},
  recipeCount: 0,
  tags: { item: {}, block: {}, fluid: {} },
  items: {},
  loot: {},
  methods: {},
  errors: 0,
  samples: [],
  finished: false,
  recipesSeen: false,
};

function labErr(where, e) {
  LAB.errors = LAB.errors + 1;
  if (LAB.samples.length < 20) LAB.samples.push(where + ': ' + String(e));
}

// Writes a text file the one way known to work on KubeJS 7 (CP-438, Mike's runs); returns the name, or ''.
// JsonIO.write bypasses KubeJS's class filter on java.nio; JsonParser.parseString avoids the LazilyParsedNumber bug
// that breaks JsonIO.toObject(JSON.parse(...)). The path is relative to the game folder.
function labWrite(path, text) {
  try {
    var JsonParser = Java.loadClass('com.google.gson.JsonParser');
    JsonIO.write(path, JsonParser.parseString(text));
    return 'JsonIO';
  } catch (e1) {
    console.log('[LABDUMP] write-error JsonIO: ' + e1);
  }
  return '';
}

function labLoad(name) {
  try {
    return Java.loadClass(name);
  } catch (e) {
    labErr('loadClass ' + name, e);
    return null;
  }
}

// Collects a Java Set, Collection or Stream of values into a JS array of strings.
function labStrings(coll) {
  var out = [];
  if (!coll) return out;
  if (coll.toArray) coll = coll.toArray();
  for (var i = 0; i < coll.length; i++) out.push(String(coll[i]));
  return out;
}

// The item registry: every id, with its max stack size. Tries the vanilla registry, then Ingredient.all.
function labItems() {
  var ids = [];
  var BuiltInRegistries = labLoad('net.minecraft.core.registries.BuiltInRegistries');
  if (BuiltInRegistries) {
    try {
      ids = labStrings(BuiltInRegistries.ITEM.keySet());
      LAB.methods.items = 'BuiltInRegistries.ITEM';
    } catch (e) {
      labErr('items registry', e);
    }
  }
  if (ids.length === 0) {
    try {
      ids = labStrings(Ingredient.all.itemIds);
      LAB.methods.items = 'Ingredient.all';
    } catch (e2) {
      labErr('items Ingredient.all', e2);
    }
  }
  for (var i = 0; i < ids.length; i++) {
    var stack = 0;
    try {
      stack = Number(Item.of(ids[i]).maxStackSize);
    } catch (e3) {
      stack = 0;
    }
    LAB.items[ids[i]] = stack;
  }
}

// All tags of one registry ('item', 'block' or 'fluid') with their members, from the vanilla registry's tag map.
function labRegistryTags(kind) {
  var BuiltInRegistries = labLoad('net.minecraft.core.registries.BuiltInRegistries');
  if (!BuiltInRegistries) return false;
  try {
    var registry = BuiltInRegistries[kind.toUpperCase()];
    var sets = registry.getTags().toArray();
    for (var i = 0; i < sets.length; i++) {
      try {
        var named = sets[i];
        // 1.21.1 returns HolderSet.Named (key() is the TagKey). Some loads return a Pair of TagKey and holder set.
        var key = named.key ? named.key() : named.getFirst();
        if (!key.location && key.key) key = key.key();
        var holders = (named.stream ? named : named.getSecond()).stream().toArray();
        var members = [];
        for (var j = 0; j < holders.length; j++)
          members.push(String(holders[j].unwrapKey().get().location()));
        LAB.tags[kind][String(key.location())] = members.sort();
      } catch (e1) {
        labErr('tag ' + kind + ' #' + i, e1);
      }
    }
    return Object.keys(LAB.tags[kind]).length > 0;
  } catch (e2) {
    labErr('tags ' + kind, e2);
    return false;
  }
}

// Every loot table, encoded with the game's own codec. Needs the running server.
function labLoot(server) {
  if (!server) return false;
  var Registries = labLoad('net.minecraft.core.registries.Registries');
  var ResourceKey = labLoad('net.minecraft.resources.ResourceKey');
  var LootTable = labLoad('net.minecraft.world.level.storage.loot.LootTable');
  var JsonOps = labLoad('com.mojang.serialization.JsonOps');
  if (!Registries || !ResourceKey || !LootTable || !JsonOps) return false;
  try {
    var holder = server.reloadableRegistries();
    var ops = server.registryAccess().createSerializationContext(JsonOps.INSTANCE);
    var ids = labStrings(holder.getKeys(Registries.LOOT_TABLE));
    for (var i = 0; i < ids.length; i++) {
      try {
        var key = ResourceKey.create(Registries.LOOT_TABLE, ids[i]);
        var out = LootTable.DIRECT_CODEC.encodeStart(ops, holder.getLootTable(key));
        LAB.loot[ids[i]] = JSON.parse(String(out.result().get().toString()));
      } catch (e1) {
        labErr('loot ' + ids[i], e1);
      }
    }
    return Object.keys(LAB.loot).length > 0;
  } catch (e2) {
    labErr('loot tables', e2);
    return false;
  }
}

// Writes the file and the done line, once. Called when the recipes are in and the loot tables were tried.
function labFinish() {
  if (LAB.finished) return;
  LAB.finished = true;
  var counts = {
    recipes: LAB.recipeCount,
    tags: Object.keys(LAB.tags.item).length,
    block_tags: Object.keys(LAB.tags.block).length,
    fluid_tags: Object.keys(LAB.tags.fluid).length,
    items: Object.keys(LAB.items).length,
    loot_tables: Object.keys(LAB.loot).length,
    errors: LAB.errors,
  };
  var how = labWrite(
    LAB_FILE,
    JSON.stringify({
      schema: LAB_SCHEMA,
      recipes: LAB.recipes,
      tags: LAB.tags,
      items: LAB.items,
      loot: LAB.loot,
      done: {
        recipes: counts.recipes,
        tags: counts.tags,
        block_tags: counts.block_tags,
        fluid_tags: counts.fluid_tags,
        items: counts.items,
        loot_tables: counts.loot_tables,
        errors: counts.errors,
        methods: LAB.methods,
        error_samples: LAB.samples,
      },
    })
  );
  console.log(
    '[LABDUMP] file ' + (how ? 'written via ' + how : 'NOT written (using the log lines)')
  );
  console.log('[LABDUMP] methods ' + JSON.stringify(LAB.methods));
  for (var s = 0; s < LAB.samples.length; s++)
    console.log('[LABDUMP] error-sample ' + LAB.samples[s]);
  console.log(
    '[LABDUMP] done recipes=' +
      counts.recipes +
      ' tags=' +
      counts.tags +
      ' block_tags=' +
      counts.block_tags +
      ' fluid_tags=' +
      counts.fluid_tags +
      ' items=' +
      counts.items +
      ' loot_tables=' +
      counts.loot_tables +
      ' errors=' +
      counts.errors
  );
}

ServerEvents.recipes(function (event) {
  var tagNames = {};

  event.forEachRecipe({}, function (recipe) {
    try {
      var id = String(recipe.id);
      var json = String(recipe.json.toString());
      console.log('[LABDUMP] recipe ' + id + ' ' + json);
      LAB.recipes[id] = JSON.parse(json);
      LAB.recipeCount = LAB.recipeCount + 1;
      var found = json.match(/"tag":"[^"]+"/g);
      if (found) {
        for (var i = 0; i < found.length; i++) {
          tagNames[found[i].substring(7, found[i].length - 1)] = true;
        }
      }
    } catch (e) {
      labErr('recipe', e);
    }
  });

  // Every tag of each registry. If the registry path fails for item tags, fall back to the tags the recipes use,
  // resolved through Ingredient (what schema 2 captured).
  var itemOk = labRegistryTags('item');
  LAB.methods.item_tags = itemOk ? 'BuiltInRegistries' : 'recipe-ingredients';
  LAB.methods.block_tags = labRegistryTags('block') ? 'BuiltInRegistries' : 'none';
  LAB.methods.fluid_tags = labRegistryTags('fluid') ? 'BuiltInRegistries' : 'none';
  if (!itemOk) {
    var names = Object.keys(tagNames);
    for (var t = 0; t < names.length; t++) {
      try {
        var ids = [];
        Ingredient.of('#' + names[t]).itemIds.forEach(function (x) {
          ids.push(String(x));
        });
        LAB.tags.item[names[t]] = ids.sort();
      } catch (e2) {
        labErr('tag ' + names[t], e2);
      }
    }
  }
  var tagNamesOut = Object.keys(LAB.tags.item);
  for (var n = 0; n < tagNamesOut.length; n++) {
    console.log(
      '[LABDUMP] tag ' + tagNamesOut[n] + ' ' + JSON.stringify(LAB.tags.item[tagNamesOut[n]])
    );
  }

  labItems();

  LAB.recipesSeen = true;
  // The recipe event may run before the server object exists. Try the loot tables now; if they cannot be read yet,
  // the loaded event below tries again and finishes the dump.
  var server = null;
  try {
    server = Utils.getServer();
  } catch (e3) {
    server = null;
  }
  if (labLoot(server)) {
    LAB.methods.loot = 'reloadableRegistries';
    labFinish();
  }
});

ServerEvents.loaded(function (event) {
  if (LAB.finished) return;
  if (!LAB.recipesSeen) {
    // A new world loads the scripts twice and the recipe event ran in the first load, which this one cannot see.
    // The recipes and tags it printed are in the log (capture.py reads them); collect what the registries give here.
    LAB.methods.recipes = 'log';
    LAB.methods.item_tags = labRegistryTags('item') ? 'BuiltInRegistries' : 'log';
    LAB.methods.block_tags = labRegistryTags('block') ? 'BuiltInRegistries' : 'none';
    LAB.methods.fluid_tags = labRegistryTags('fluid') ? 'BuiltInRegistries' : 'none';
    labItems();
  }
  if (labLoot(event.server)) {
    LAB.methods.loot = 'reloadableRegistries';
  } else {
    LAB.methods.loot = 'none';
  }
  labFinish();
});
