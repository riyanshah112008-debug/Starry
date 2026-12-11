// ==========================================
// 🚀 STARRY SUPREME GLOBAL DEPLOY ENGINE
// File Path: deploy-commands.js
// ==========================================
require('dotenv').config();
const { 
    REST, 
    Routes, 
    PermissionFlagsBits, 
    SlashCommandBuilder, 
    ContextMenuCommandBuilder,
    ApplicationCommandType,
    ApplicationIntegrationType,
    InteractionContextType,
    ChannelType 
} = require('discord.js');

const ADMIN = PermissionFlagsBits.Administrator.toString();
const MANAGE_GUILD = PermissionFlagsBits.ManageGuild.toString();
const MANAGE_ROLES = PermissionFlagsBits.ManageRoles.toString();
const MANAGE_CHANNELS = PermissionFlagsBits.ManageChannels.toString();
const MODERATE_MEMBERS = PermissionFlagsBits.ModerateMembers.toString();

// Helper to safely require modules across relative path variants
function safeRequire(paths) {
    for (const p of paths) {
        try {
            return require(p);
        } catch (e) {
            // Continue candidate search
        }
    }
    return null;
}

// 1. BUILD AUTOROLE COMMAND DEFINITION
const autoroleOptions = [
    { name: 'sticky_roles', type: 5, required: false, description: 'Enable or disable restoring previous roles on rejoin' }
];

for (let i = 1; i <= 24; i++) {
    autoroleOptions.push({ name: `role${i}`, type: 8, required: false, description: `Select role #${i} to add to the autorole list` });
}

const autoroleCommandDef = {
    name: 'autorole',
    description: 'Set up multiple autoroles for when members join',
    default_member_permissions: ADMIN,
    options: autoroleOptions
};

// 2. SAFELY IMPORT ALL MODULE PAYLOADS
let masterPayloads = [];

// Master Systems Payloads (Starry Module)
const masterModule = safeRequire(['./src/modules/starry', './modules/starry', './src/modules/masterChannelSystems', './modules/masterChannelSystems']);
if (masterModule) {
    if (masterModule.modMasterPayload) masterPayloads.push(masterModule.modMasterPayload);
    if (masterModule.autoModMasterPayload) masterPayloads.push(masterModule.autoModMasterPayload);
    if (masterModule.ignorePayload) masterPayloads.push(masterModule.ignorePayload);
    if (masterModule.unignorePayload) masterPayloads.push(masterModule.unignorePayload);
}

// Tracker Payload
const trackerModule = safeRequire(['./src/modules/tracker', './modules/tracker']);
if (trackerModule && trackerModule.data) {
    masterPayloads.push(trackerModule.data.toJSON ? trackerModule.data.toJSON() : trackerModule.data);
}

// AFK Command Payload
const afkModule = safeRequire(['./src/modules/afk', './modules/afk']);
if (afkModule && afkModule.afkPayload) {
    masterPayloads.push(afkModule.afkPayload);
}

// Whisper Vault commands
const whisperModule = safeRequire(['./src/modules/confession', './modules/confession']);
if (whisperModule) {
    if (whisperModule.setupPayload) masterPayloads.push(whisperModule.setupPayload);
    if (whisperModule.confessPayload) masterPayloads.push(whisperModule.confessPayload);
}

// Translator Engine Payload
const translatorModule = safeRequire(['./src/modules/translator', './modules/translator']);
if (translatorModule) {
    if (translatorModule.translatorPayload) masterPayloads.push(translatorModule.translatorPayload);
    if (translatorModule.translateContextPayload) masterPayloads.push(translatorModule.translateContextPayload);
}

const socialModule = safeRequire(['./src/modules/socialActions', './modules/socialActions']);
const vcmodModule = safeRequire(['./src/commands/moderation/vcmod', './commands/moderation/vcmod']);
if (vcmodModule && vcmodModule.data) {
    masterPayloads.push(vcmodModule.data.toJSON ? vcmodModule.data.toJSON() : vcmodModule.data);
}

const portalModule = safeRequire(['./src/commands/utility/portal', './commands/utility/portal']);
if (portalModule && portalModule.data) {
    masterPayloads.push(portalModule.data.toJSON ? portalModule.data.toJSON() : portalModule.data);
}

const birthdayModule = safeRequire(['./src/commands/utility/birthday', './commands/utility/birthday']);
if (birthdayModule && birthdayModule.data) {
    masterPayloads.push(birthdayModule.data.toJSON ? birthdayModule.data.toJSON() : birthdayModule.data);
}

// pulse is intentionally excluded from global slash-command deployment.

// spark is intentionally excluded from global slash-command deployment.

const raidModule = safeRequire(['./src/commands/game/raid', './commands/game/raid']);
if (raidModule && raidModule.data) {
    masterPayloads.push(raidModule.data.toJSON ? raidModule.data.toJSON() : raidModule.data);
}

// catchup is intentionally excluded from global slash-command deployment.

const massRolesModule = safeRequire(['./src/commands/moderation/massroles', './commands/moderation/massroles']);
if (massRolesModule && massRolesModule.data) masterPayloads.push(massRolesModule.data.toJSON ? massRolesModule.data.toJSON() : massRolesModule.data);

const chronosModule = safeRequire(['./src/commands/utility/chronos', './commands/utility/chronos']);
if (chronosModule && chronosModule.data) {
    masterPayloads.push(chronosModule.data.toJSON ? chronosModule.data.toJSON() : chronosModule.data);
}

// AI-generated Gazette command is intentionally not registered as a slash command.

// codeStudio is intentionally excluded from global slash-command deployment.

const botavatarModule = safeRequire(['./src/commands/moderation/botavatar', './commands/moderation/botavatar']);
if (botavatarModule && botavatarModule.data) {
    masterPayloads.push(botavatarModule.data.toJSON ? botavatarModule.data.toJSON() : botavatarModule.data);
}

const commands = [
    ...masterPayloads,

    // VOICE HUB
    { name: 'djpanel', description: '🎛️ Post the ultimate interactive Starry DJ & Voice Control Hub', default_member_permissions: '16' },

    // MUSIC COMMANDS
    { 
        name: 'play', 
        description: '🎵 Play high-fidelity audio from SoundCloud, Spotify, or YouTube', 
        options: [{ 
            name: 'song', 
            type: 3, 
            required: true, 
            description: 'Song title, artist, or music link', 
            autocomplete: true 
        }] 
    },
    { 
        name: 'search', 
        description: '🔍 Interactive search across SoundCloud, Spotify, Apple Music & YouTube', 
        options: [{ 
            name: 'query', 
            type: 3, 
            required: true, 
            description: 'Song title or artist to search', 
            autocomplete: true 
        }] 
    },
    { name: 'skip', description: 'Skip the current song' },
    { name: 'stop', description: 'Stop the music and clear the queue' },
    { name: 'queue', description: 'View and interactively manage the current music queue' },
    { name: 'volume', description: 'Change the music volume', options: [{ name: 'amount', type: 4, required: true, description: 'Volume from 1 to 100', min_value: 1, max_value: 100 }] },

    // 🌟 SETUP WELCOME COMMAND
    new SlashCommandBuilder()
        .setName('setupwelcome')
        .setDescription('Set up the channel for automated server welcome messages')
        .addChannelOption(option => 
            option.setName('channel')
                .setDescription('The text channel to send welcome cards in')
                .addChannelTypes(ChannelType.GuildText)
                .setRequired(true)
        )
        .setDefaultMemberPermissions(PermissionFlagsBits.ManageGuild)
        .toJSON(),

    // 👋 SETUP GOODBYE COMMAND
    new SlashCommandBuilder()
        .setName('setupgoodbye')
        .setDescription('Set up the channel for automated server goodbye messages')
        .addChannelOption(option => 
            option.setName('channel')
                .setDescription('The text channel to send goodbye cards in')
                .addChannelTypes(ChannelType.GuildText)
                .setRequired(true)
        )
        .setDefaultMemberPermissions(PermissionFlagsBits.ManageGuild)
        .toJSON(),

    // 🎨 MASTER EMBED VISUALITY STUDIO
    new SlashCommandBuilder()
        .setName('customize')
        .setDescription('Universal Embed Visuality Studio - Customize welcome, goodbye, levels & server theme')
        .addStringOption(option =>
            option.setName('feature')
                .setDescription('Select specific feature visualizer to open')
                .setRequired(false)
                .addChoices(
                    { name: '🌸 Welcome Embeds', value: 'welcome' },
                    { name: '🥀 Goodbye Embeds', value: 'goodbye' },
                    { name: '📊 Level-Up Cards', value: 'levels' },
                    { name: '🎨 Server Embed Theme', value: 'theme' }
                )
        )
        .setDefaultMemberPermissions(PermissionFlagsBits.ManageGuild)
        .toJSON(),

    // One command opens the complete leveling control panel.
    new SlashCommandBuilder()
        .setName('leveling')
        .setDescription('Open Starry’s complete leveling setup and control panel')
        .setDefaultMemberPermissions(PermissionFlagsBits.ManageGuild)
        .toJSON(),

    // 📥 GLOBAL EMOJI & STICKER STEALER COMMANDS
    new SlashCommandBuilder()
        .setName('steal')
        .setDescription('📥 Steal emojis or stickers from text or messages')
        .setIntegrationTypes(
            ApplicationIntegrationType.GuildInstall, 
            ApplicationIntegrationType.UserInstall
        )
        .setContexts(
            InteractionContextType.Guild, 
            InteractionContextType.BotDM, 
            InteractionContextType.PrivateChannel
        )
        .addStringOption(option => 
            option.setName('emojis')
                .setDescription('Paste emojis or text containing emojis to steal')
                .setRequired(true)
        )
        .toJSON(),

    // 🎨 ZERO-BOOST NAME COLOR & HEX BLEND SUITE
    new SlashCommandBuilder()
        .setName('color')
        .setDescription('🎨 Customize username color with hex blends or zero-role server profile mode')
        .addSubcommand(sub =>
            sub.setName('profile')
                .setDescription('Apply hex blend directly to Server Profile without creating ANY roles (Zero-role mode)')
                .addStringOption(opt => opt.setName('color1').setDescription('First hex color or preset name (e.g. #FF0055 or cyberpunk)').setRequired(true))
                .addStringOption(opt => opt.setName('color2').setDescription('Second hex color (optional for blend)').setRequired(false))
                .addIntegerOption(opt => opt.setName('ratio').setDescription('Blend ratio percentage (0-100, default 50)').setMinValue(0).setMaxValue(100).setRequired(false))
        )
        .addSubcommand(sub =>
            sub.setName('blend')
                .setDescription('Blend two hex colors together optically (No server boosts needed!)')
                .addStringOption(opt => opt.setName('color1').setDescription('First hex color (e.g. #FF0055)').setRequired(true))
                .addStringOption(opt => opt.setName('color2').setDescription('Second hex color (e.g. #00E5FF)').setRequired(true))
                .addIntegerOption(opt => opt.setName('ratio').setDescription('Blend ratio percentage (0-100, default 50)').setMinValue(0).setMaxValue(100).setRequired(false))
        )
        .addSubcommand(sub =>
            sub.setName('set')
                .setDescription('Apply a single solid hex color to your username')
                .addStringOption(opt => opt.setName('hex').setDescription('6-digit hex color (e.g. #FF73FA)').setRequired(true))
        )
        .addSubcommand(sub =>
            sub.setName('preset')
                .setDescription('Apply a hand-crafted aesthetic blend preset')
                .addStringOption(opt => 
                    opt.setName('name')
                        .setDescription('Select an aesthetic blend preset')
                        .setRequired(true)
                        .addChoices(
                            { name: '🌅 Sunset Horizon (#FF512F ➔ #DD2476)', value: 'sunset' },
                            { name: '⚡ Cyberpunk 2099 (#FF007F ➔ #7928CA)', value: 'cyberpunk' },
                            { name: '🌊 Oceanic Depths (#00F2FE ➔ #4FACFE)', value: 'ocean' },
                            { name: '🍬 Cotton Candy (#FFAFBD ➔ #C9FFBF)', value: 'cotton_candy' },
                            { name: '🌌 Northern Aurora (#00F260 ➔ #0575E6)', value: 'aurora' },
                            { name: '💿 Holographic Prism (#A9FFFF ➔ #FFCCCC)', value: 'holographic' },
                            { name: '🔥 Phoenix Blaze (#F12711 ➔ #F5AF19)', value: 'fire' },
                            { name: '🪻 Lavender Mist (#C471ED ➔ #F64F59)', value: 'lavender' },
                            { name: '💎 Mystic Emerald (#11998E ➔ #38EF7D)', value: 'emerald' },
                            { name: '✨ Supernova Galaxy (#3A1C71 ➔ #D76D77)', value: 'galaxy' },
                            { name: '🌸 Cherry Blossom (#FFA8A8 ➔ #FC6C85)', value: 'sakura' },
                            { name: '🌴 Vaporwave Dream (#FF71CE ➔ #01CDFE)', value: 'vaporwave' }
                        )
                )
        )
        .addSubcommand(sub =>
            sub.setName('random')
                .setDescription('Generate and equip a random vibrant color blend')
        )
        .addSubcommand(sub =>
            sub.setName('preview')
                .setDescription('Preview an optical color blend without changing your role')
                .addStringOption(opt => opt.setName('color1').setDescription('First hex color (e.g. #FF0055)').setRequired(true))
                .addStringOption(opt => opt.setName('color2').setDescription('Second hex color (e.g. #00E5FF)').setRequired(false))
        )
        .addSubcommand(sub =>
            sub.setName('info')
                .setDescription('View your active custom color role and contrast analysis')
                .addUserOption(opt => opt.setName('user').setDescription('Member to inspect (optional)').setRequired(false))
        )
        .addSubcommand(sub =>
            sub.setName('remove')
                .setDescription('Remove your custom name color role and reset to default')
        )
        .toJSON(),

    new ContextMenuCommandBuilder()
        .setName('Steal Emojis')
        .setType(ApplicationCommandType.Message)
        .setIntegrationTypes(
            ApplicationIntegrationType.GuildInstall, 
            ApplicationIntegrationType.UserInstall
        )
        .setContexts(
            InteractionContextType.Guild, 
            InteractionContextType.BotDM, 
            InteractionContextType.PrivateChannel
        )
        .toJSON()
];

if (socialModule && socialModule.socialCommandPayload) {
    commands.push(socialModule.socialCommandPayload);
}

// Social actions are intentionally exposed only through the grouped /social command.
// This avoids spending one global application-command slot per individual action.

// Server prefix configuration remains a normal utility command.
commands.push(
    new SlashCommandBuilder()
        .setName('setprefix')
        .setDescription('⚙️ Set a custom prefix for this server')
        .setContexts([0])
        .setIntegrationTypes([0])
        .setDefaultMemberPermissions(PermissionFlagsBits.ManageGuild)
        .addStringOption(option =>
            option.setName('prefix')
                .setDescription('The new prefix (e.g. ! or ? or -)')
                .setRequired(true)
        )
        .toJSON()
);

commands.push(
    autoroleCommandDef,
    { name: 'role', description: 'Manage server roles', default_member_permissions: MANAGE_ROLES, options: [{ name: 'create', type: 1, description: 'Create role', options: [{ name: 'name', type: 3, required: true, description: 'Role name' }] }] },
    { name: 'restore-roles', description: '⚖️ Return the roles that were removed from a user back to them', default_member_permissions: MANAGE_ROLES, options: [
        { name: 'restore', type: 1, description: 'Give back all roles previously removed from a user', options: [
            { name: 'target', type: 8, required: true, description: 'The user to restore roles to' },
            { name: 'reason', type: 3, required: false, description: 'Why the roles are being restored' }
        ]},
        { name: 'history', type: 1, description: 'Show which roles were removed from a user', options: [
            { name: 'target', type: 8, required: true, description: 'The user to look up' }
        ]}
    ]},
    
    new SlashCommandBuilder()
        .setName('reactionroles')
        .setDescription('Open the interactive reaction-role panel builder')
        .setDefaultMemberPermissions(PermissionFlagsBits.ManageRoles)
        .addChannelOption(option =>
            option.setName('channel')
                .setDescription('Where to publish the role panel (defaults to this channel)')
                .addChannelTypes(ChannelType.GuildText, ChannelType.GuildAnnouncement)
                .setRequired(false)
        )
        .toJSON(),

    { name: 'setlogs', description: 'Set server log channel', default_member_permissions: ADMIN, options: [{ name: 'channel', type: 7, required: true, description: 'Channel' }] },
    { name: 'setupvc', description: 'Configure join-to-create voice channel', default_member_permissions: MANAGE_CHANNELS, options: [{ name: 'channel', type: 7, required: true, description: 'Voice channel' }] },
    { name: 'help', description: 'Show bot command list with 100+ commands' },
    { name: 'ping', description: 'Check bot latency and multi-bot cluster status' },
    { name: 'activatepremium', description: 'Activate Premium', options: [{ name: 'server_id', type: 3, required: false, description: 'Server/User ID' }] },
    { name: 'avatar', description: '🖼️ Display user profile avatar in high resolution', options: [{ name: 'user', type: 6, required: false, description: 'Target user' }] },
    { name: 'banner', description: '🎨 Display user or server profile banner', options: [{ name: 'user', type: 6, required: false, description: 'Target user' }] },
    { name: 'rank', description: '👑 Check user level and XP ranking', options: [{ name: 'user', type: 6, required: false, description: 'Target user' }] },
    { name: 'leaderboard', description: '🏆 Display top server members by level and wealth' },
    { name: 'balance', description: '💰 View your cash wallet and bank balance' },
    { name: 'daily', description: '🎁 Claim daily bonus credits ($500)' },
    { name: 'work', description: '💼 Work and earn money' },
    { name: 'inventory', description: '🎒 View items and treasures stored in your backpack', options: [{ name: 'user', type: 6, required: false, description: 'Target user' }] },
    { name: 'profile', description: '👤 View complete anime profile card, marriage, badges, and wealth', options: [{ name: 'user', type: 6, required: false, description: 'Target member' }] },
    { name: 'marry', description: '💍 Propose marriage to another member', options: [{ name: 'user', type: 6, required: true, description: 'Member to marry' }] },
    { name: 'divorce', description: '💔 End your current marriage' },
    { name: 'ship', description: '💘 Calculate love compatibility between two members', options: [{ name: 'user', type: 6, required: true, description: 'First user' }, { name: 'user2', type: 6, required: false, description: 'Second user' }] },
    { name: 'pet', description: '🐾 Manage, adopt, feed, and play with your companion pet', options: [{ name: 'action', type: 3, required: false, description: 'Action (adopt, feed, play)' }, { name: 'name', type: 3, required: false, description: 'Pet name or species' }] },
    { name: 'anime', description: '📺 Search anime synopsis, scores, and episodes on AniList', options: [{ name: 'title', type: 3, required: true, description: 'Anime title' }] },
    {
        name: 'setlanguage',
        description: '🌐 Change the server language or view the active language across 14 languages',
        default_member_permissions: ADMIN,
        options: [
            {
                name: 'language',
                type: 3,
                required: false,
                description: 'Select server language',
                choices: [
                    { name: '🇬🇧 English', value: 'en' },
                    { name: '🇪🇸 Español (Spanish)', value: 'es' },
                    { name: '🇧🇷 Português (Portuguese)', value: 'pt' },
                    { name: '🇯🇵 日本語 (Japanese)', value: 'ja' },
                    { name: '🇮🇳 हिन्दी (Hindi)', value: 'hi' },
                    { name: '🇫🇷 Français (French)', value: 'fr' },
                    { name: '🇩🇪 Deutsch (German)', value: 'de' },
                    { name: '🇷🇺 Русский (Russian)', value: 'ru' },
                    { name: '🇮🇩 Bahasa Indonesia', value: 'id' },
                    { name: '🇮🇹 Italiano (Italian)', value: 'it' },
                    { name: '🇻🇳 Tiếng Việt (Vietnamese)', value: 'vi' },
                    { name: '🇹🇷 Türkçe (Turkish)', value: 'tr' },
                    { name: '🇸🇦 العربية (Arabic)', value: 'ar' },
                    { name: '🇰🇷 한국어 (Korean)', value: 'ko' }
                ]
            }
        ]
    },
    {
        name: 'sussetup',
        description: '🛡️ Configure Starry suspicious-account and inactivity monitoring',
        default_member_permissions: MANAGE_GUILD,
        options: [
            { name: 'enabled', type: 5, required: false, description: 'Enable or disable member risk monitoring' },
            { name: 'channel', type: 7, channel_types: [0], required: false, description: 'Channel for join-risk and inactivity alerts' },
            { name: 'staff_role', type: 8, required: false, description: 'Role to ping for young-account and inactivity reviews' },
            { name: 'inactivity_days', type: 4, required: false, min_value: 1, max_value: 90, description: 'Days without a message before staff are alerted (default 14)' },
            { name: 'account_age_days', type: 4, required: false, min_value: 0, max_value: 365, description: 'Flag accounts this many days old or newer (default 7)' }
        ]
    },
    {
        name: 'ticketsetup',
        description: '🎫 Setup and deploy the interactive support ticket panel in your server',
        default_member_permissions: ADMIN,
        options: [
            {
                name: 'channel',
                type: 7,
                channel_types: [0],
                required: false,
                description: 'Target channel to post the ticket panel (default: current channel)'
            },
            {
                name: 'role',
                type: 8,
                required: false,
                description: 'Support/Staff role with permission to view and claim tickets'
            },
            {
                name: 'category',
                type: 7,
                channel_types: [4],
                required: false,
                description: 'Category where newly created tickets will be opened'
            },
            {
                name: 'title',
                type: 3,
                required: false,
                description: 'Custom title for the ticket embed'
            },
            {
                name: 'description',
                type: 3,
                required: false,
                description: 'Custom description text for the ticket panel'
            }
        ]
    },
    {
        name: 'ticket',
        description: '🎫 Comprehensive ticket management system',
        options: [
            {
                name: 'setup',
                type: 1,
                description: 'Setup and deploy the interactive ticket panel',
                options: [
                    { name: 'channel', type: 7, channel_types: [0], required: false, description: 'Target channel' },
                    { name: 'role', type: 8, required: false, description: 'Support/Staff role' },
                    { name: 'category', type: 7, channel_types: [4], required: false, description: 'Ticket category' },
                    { name: 'title', type: 3, required: false, description: 'Panel title' },
                    { name: 'description', type: 3, required: false, description: 'Panel description' }
                ]
            },
            {
                name: 'close',
                type: 1,
                description: 'Close the current ticket channel',
                options: [
                    { name: 'reason', type: 3, required: false, description: 'Reason for closing ticket' }
                ]
            },
            {
                name: 'add',
                type: 1,
                description: 'Add a user to the current ticket',
                options: [
                    { name: 'user', type: 6, required: true, description: 'User to add' }
                ]
            },
            {
                name: 'remove',
                type: 1,
                description: 'Remove a user from the current ticket',
                options: [
                    { name: 'user', type: 6, required: true, description: 'User to remove' }
                ]
            },
            {
                name: 'claim',
                type: 1,
                description: 'Claim the current ticket as staff'
            },
            {
                name: 'transcript',
                type: 1,
                description: 'Generate and save a transcript of this ticket'
            },
            {
                name: 'delete',
                type: 1,
                description: 'Permanently delete this closed ticket channel'
            }
        ]
    },
    {
        name: 'applysetup',
        description: '📋 Spawn the server staff & partner application panel',
        default_member_permissions: ADMIN,
        options: [
            {
                name: 'channel',
                type: 7,
                channel_types: [0],
                required: false,
                description: 'Target channel for the application panel'
            }
        ]
    }
);

const REMOVED_AI_CODE_SLASH_COMMANDS = new Set([
    'ai', 'vision', 'image', 'summarize', 'codebot', 'code-studio',
    'setup-starry', 'ask', 'gemini', 'gpt', 'dev-council',
    'catchup', 'pulse', 'spark', 'gazette'
]);

// 3. STRICT DEDUPLICATION ENGINE & DISCORD 100-COMMAND LIMIT ENFORCER
const commandMap = new Map();
commands.forEach(cmd => { 
    if (cmd) {
        const jsonCmd = typeof cmd.toJSON === 'function' ? cmd.toJSON() : cmd;
        if (jsonCmd.name) {
            const commandName = String(jsonCmd.name).trim().toLowerCase();
            if (REMOVED_AI_CODE_SLASH_COMMANDS.has(commandName)) {
                console.warn(`[COMMAND CLEANUP] Excluding removed AI/code slash command /${commandName}.`);
                return;
            }
            if (commandMap.has(commandName)) {
                console.warn(`⚠️ [Slash Registry] Duplicate "/${commandName}" definition detected; keeping the first definition.`);
                return;
            }
            // Enable User Install (0 = Guild, 1 = User) and all Contexts (0 = Guild, 1 = Bot DM, 2 = Private Channel)
            if (!jsonCmd.integration_types) jsonCmd.integration_types = [0, 1];
            if (!jsonCmd.contexts) jsonCmd.contexts = [0, 1, 2];
            commandMap.set(commandName, jsonCmd);
        }
    }
});

// 🛡️ DISCORD OFFICIAL LIMITS:
// 1. Chat Input (Slash Commands): 100 maximum per application
// 2. User Context Menus: 5 maximum per application
// 3. Message Context Menus: 5 maximum per application
const MAX_CHAT_INPUT_LIMIT = 100;
const MAX_CONTEXT_LIMIT = 5;

const allCommands = Array.from(commandMap.values());
const chatInputList = allCommands.filter(c => !c.type || c.type === 1);
const userContextList = allCommands.filter(c => c.type === 2);
const msgContextList = allCommands.filter(c => c.type === 3);

if (chatInputList.length > MAX_CHAT_INPUT_LIMIT) {
    console.warn(`⚠️ [LIMIT GUARD] Chat input commands (${chatInputList.length}) exceed Discord hard limit of ${MAX_CHAT_INPUT_LIMIT}! Auto-capping to ${MAX_CHAT_INPUT_LIMIT} to prevent DiscordAPIError[30032]...`);
}

const safeChatInputs = chatInputList.slice(0, MAX_CHAT_INPUT_LIMIT);
const safeUserContext = userContextList.slice(0, MAX_CONTEXT_LIMIT);
const safeMsgContext = msgContextList.slice(0, MAX_CONTEXT_LIMIT);

const omittedCommands = [
    ...chatInputList.slice(MAX_CHAT_INPUT_LIMIT),
    ...userContextList.slice(MAX_CONTEXT_LIMIT),
    ...msgContextList.slice(MAX_CONTEXT_LIMIT)
];
const finalPayload = [...safeChatInputs, ...safeUserContext, ...safeMsgContext];
console.log(`📊 [COMMAND AUDIT] Prepared ${finalPayload.length} unique application commands (${safeChatInputs.length}/100 chat inputs, ${safeUserContext.length}/5 user context, ${safeMsgContext.length}/5 msg context).`);
if (omittedCommands.length) {
    console.error(`❌ [COMMAND AUDIT] ${omittedCommands.length} commands exceed Discord's application-command limits and will NOT be registered:`);
    console.error(omittedCommands.map(command => `/${command.name}`).join(', '));
}

// 4. GLOBAL DEPLOYMENT FUNCTION
async function deployCommands(client) {
    let cleanTokenFn = (t) => {
        if (!t) return '';
        let s = String(t).trim();
        if (s.includes('=')) s = s.split('=').slice(1).join('=').trim();
        return s.replace(/[\u200B-\u200D\uFEFF\u00A0]/g, '').replace(/[\r\n\t]/g, '').trim().replace(/^["'`\u201C\u201D\u2018\u2019]+|["'`\u201C\u201D\u2018\u2019]+$/g, '').replace(/^Bot\s+/i, '');
    };
    try {
        const sanitizer = require('./src/utils/tokenSanitizer') || require('./utils/tokenSanitizer');
        if (sanitizer && sanitizer.cleanToken) cleanTokenFn = sanitizer.cleanToken;
    } catch (e) {}

    const token = cleanTokenFn(process.env.DISCORD_TOKEN || process.env.BOT_TOKEN || process.env.TOKEN || '');
    let clientId = process.env.CLIENT_ID || process.env.APPLICATION_ID;

    if (!token) throw new Error('🛑 CRITICAL: DISCORD_TOKEN, BOT_TOKEN, or TOKEN environment variable must be set.');

    if (!clientId) {
        try { 
            clientId = Buffer.from(token.split('.')[0], 'base64').toString('utf-8'); 
        } catch (e) {
            throw new Error('🛑 Could not parse CLIENT_ID from TOKEN.');
        }
    }

    const rest = new REST({ version: '10' }).setToken(token);

    try {
        console.log(`🌍 [GLOBAL SYNC] Registering ${finalPayload.length} application commands globally across all servers...`);

        const result = await rest.put(Routes.applicationCommands(clientId), { body: finalPayload });
        console.log(`✅ Successfully deployed ${result.length} commands globally!`);

        return result;
    } catch (error) {
        console.error('❌ Discord API Rejected Command Payload:', error);
        throw error;
    }
}

if (require.main === module) {
    deployCommands()
        .then(() => process.exit(0))
        .catch(err => {
            console.error('❌ Command deployment failed:', err);
            process.exit(1);
        });
}

module.exports = { commands: finalPayload, deployCommands };
