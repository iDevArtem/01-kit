// Executed locally by mongosh. No credentials in argv, connection URLs or logs.
const fs = require("fs");
const secret = name => fs.readFileSync("/data/db/keys/" + name, "utf8").trim();
const name = process.env.KIT_DATABASE;
const host = process.env.KIT_MONGO_HOST + ":27017";
const admin = db.getSiblingDB("admin");
const app = db.getSiblingDB(name);
const first = !fs.existsSync("/data/db/keys/complete");
function requireState(condition, message) {
    if (!condition) throw new Error(message);
}
function login(database, user) {
    requireState(database.auth("kit_" + user, secret(user)).ok === 1, "Authentication failed");
}
function primary() {
    const hello = admin.runCommand({hello: 1});
    return hello.isWritablePrimary && hello.setName === "kit" &&
        hello.me === host && hello.hosts.length === 1 && hello.hosts[0] === host;
}
if (first) {
    const hello = admin.runCommand({hello: 1});
    if (!hello.setName) {
        try {
            admin.runCommand({replSetGetStatus: 1});
            throw new Error("Unexpected replica state");
        } catch (error) {
            if (error.code !== 94) throw error;
        }
        const result = admin.runCommand({replSetInitiate: {_id: "kit", members: [{_id: 0, host}]}});
        requireState(result.ok === 1, "Replica initialization failed");
    }
}
for (let i = 0; i < 120 && !primary(); i++) sleep(250);
requireState(primary(), "Unexpected replica configuration or no primary");
if (process.env.KIT_HEALTH) {
    login(app, "api");
    requireState(app.runCommand({listCollections: 1, nameOnly: true}).ok === 1, "Database unavailable");
    quit(0);
}
const adminRoles = [{role: "userAdminAnyDatabase", db: "admin"}, {role: "clusterMonitor", db: "admin"}];
if (first) {
    try {
        login(admin, "admin");
        admin.logout();
    } catch {
        // Only possible through the localhost exception before the first user exists.
        admin.createUser({user: "kit_admin", pwd: secret("admin"), roles: adminRoles});
    }
}
login(admin, "admin");
const config = admin.runCommand({replSetGetConfig: 1}).config;
requireState(config._id === "kit" && config.members.length === 1 &&
    config.members[0].host === host && config.members[0]._id === 0, "Replica conflict");
const privileges = (collection, ...actions) => ({resource: {db: name, collection}, actions});
const roles = {
    api: [privileges("", "find", "insert", "update", "remove", "listCollections",
        "listIndexes", "createIndex", "createCollection")],
    worker: [
        privileges("", "listIndexes"),
        ...["schema_migrations", "storage_bindings", "files", "file_versions", "users",
            "connections", "members", "projects"].map(table => privileges(table, "find")),
        privileges("workers", "find", "insert", "update"),
        privileges("jobs", "find", "insert", "update"),
        privileges("notifications", "insert"),
        privileges("uploads", "find", "update", "remove"),
        privileges("workspaces", "find", "update"),
    ],
};
const sortedRoles = list => list.map(r => r.db + "." + r.role).sort().join(",");
const sortedGrants = list => list.map(p => JSON.stringify([
    p.resource.db, p.resource.collection, [...p.actions].sort()
])).sort().join(",");
function verifyUser(database, user, expected) {
    const current = database.getUser("kit_" + user);
    requireState(current && sortedRoles(current.roles) === sortedRoles(expected), "User role conflict");
}
verifyUser(admin, "admin", adminRoles);
for (const [user, grants] of Object.entries(roles)) {
    const role = "kit_" + user;
    if (first && !app.getRole(role)) app.createRole({role, privileges: grants, roles: []});
    const current = app.getRole(role, {showPrivileges: true});
    requireState(current && !current.roles.length && sortedGrants(current.privileges) === sortedGrants(grants),
        "Service privileges mismatch");
    const expected = [{role, db: name}];
    if (first && !app.getUser(role)) app.createUser({user: role, pwd: secret(user), roles: expected});
    verifyUser(app, user, expected);
}
admin.logout();
for (const user of Object.keys(roles)) {
    login(app, user);
    app.logout();
}
