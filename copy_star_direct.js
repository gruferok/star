const fs = require('fs');
const path = require('path');

const src = "C:\\Program Files (x86)\\Steam\\steamapps\\common\\star conflict";
const rootDir = __dirname;

const MAX_SIZE = 100 * 1024 * 1024; // 100 MB limit

// Remove old files/folders except .git and script itself
const items = fs.readdirSync(rootDir, { withFileTypes: true });
for (let item of items) {
    if (item.name === '.git' || item.name === 'copy_star_direct.js' || item.name === 'copy_star_files.js' || item.name === 'copy_star_files.py') {
        continue;
    }
    const fullPath = path.join(rootDir, item.name);
    try {
        fs.rmSync(fullPath, { recursive: true, force: true });
        console.log(`Removed old: ${item.name}`);
    } catch (e) {
        console.log(`Could not remove ${item.name}: ${e.message}`);
    }
}

function walkDir(currentDir) {
    const entries = fs.readdirSync(currentDir, { withFileTypes: true });
    for (let entry of entries) {
        const srcPath = path.join(currentDir, entry.name);
        if (entry.name === '.git') continue;

        const relPath = path.relative(src, srcPath);
        const dstPath = path.join(rootDir, relPath);

        if (entry.isDirectory()) {
            fs.mkdirSync(dstPath, { recursive: true });
            walkDir(srcPath);
        } else if (entry.isFile()) {
            const stats = fs.statSync(srcPath);
            if (stats.size > MAX_SIZE) {
                console.log(`Skipping large file (>100MB): ${relPath} (${(stats.size / 1024 / 1024).toFixed(2)} MB)`);
                continue;
            }
            fs.mkdirSync(path.dirname(dstPath), { recursive: true });
            fs.copyFileSync(srcPath, dstPath);
        }
    }
}

console.log("Copying Star Conflict files directly to root...");
walkDir(src);
console.log("Done copying Star Conflict files!");
