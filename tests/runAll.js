'use strict';

const { spawnSync } = require('node:child_process');

const suites = [
  ['Starry emoji pack loader', '--test', 'tests/starryEmojiPack.test.js'],
  ['Media-safe anti-abuse policy', '--test', 'tests/antiAbuseMedia.test.js'],
  ['Persistent component collector policy', '--test', 'tests/persistentComponentPolicy.test.js'],
  ['Global interaction guard', '--test', 'tests/interactionHandler.test.js'],
  ['Global interaction guard syntax', '--check', 'src/utils/interactionHandler.js'],
  ['Whisper Vault module', '--test', 'tests/whisperVault.test.js'],
  ['Whisper Vault module syntax', '--check', 'src/modules/confession.js'],
  ['Discord snowflake validation', 'tests/discordSnowflake.test.js'],
  ['Birthday role cleanup', 'tests/birthdayRoleCleanup.test.js'],
  ['Canonical Render public URL', '--test', 'tests/tunnelManager.test.js'],
  ['HTTP security headers and source map policy', '--test', 'tests/securityHeaders.test.js'],
  ['Dashboard origins', 'tests/dashboardOrigins.test.js'],
  ['One-time OAuth handoff', '--test', 'tests/oauthHandoff.test.js'],
  ['Turnstile-backed OAuth login grants', '--test', 'tests/oauthLoginGrant.test.js'],
  ['Cloudflare Turnstile verification', '--test', 'tests/turnstile.test.js'],
  ['HttpOnly browser sessions and CSRF', '--test', 'tests/browserSession.test.js'],
  ['Turnstile OAuth route integration', '--test', 'tests/turnstileLogin.test.js'],
  ['Cloudflare Turnstile verifier syntax', '--check', 'src/utils/turnstile.js'],
  ['Turnstile OAuth route syntax', '--check', 'src/modules/turnstileLogin.js'],
  ['Premium order access control', '--test', 'tests/paymentOrderAccess.test.js'],
  ['Spotify OAuth one-time state', '--test', 'tests/spotifyOAuthState.test.js'],
  ['Spotify token encryption', '--test', 'tests/spotifyTokenCrypto.test.js'],
  ['Spotify OAuth redirect URI', '--test', 'tests/spotifyOAuthRedirect.test.js'],
  ['Verification', 'tests/verification.test.js'],
  ['Music player resolver', 'tests/musicPlayerResolver.test.js'],
  ['Music playback lifecycle', '--test', 'tests/musicPlaybackLifecycle.test.js'],
  ['Interactive module control panel', '--test', 'tests/moduleControlPanel.test.js'],
  ['Music 24/7 and automatic mastering', '--test', 'tests/musicStayConnected.test.js'],
  ['Music 24/7 command syntax', '--check', 'src/commands/music/stay.js'],
  ['Music native engine syntax', '--check', 'src/utils/nativeAudioEngine.js'],
  ['Music manager syntax', '--check', 'src/utils/musicManager.js'],
  ['Music controller syntax', '--check', 'src/modules/musicController.js'],
  ['AI vision', 'tests/aiVision.test.js'],
  ['Bot avatar', 'tests/botAvatar.test.js'],
  ['Bot Studio', 'tests/botStudio.test.js'],
  ['Color blend', 'tests/colorBlend.test.js'],
  ['Media permissions', 'tests/mediaPerms.test.js'],
  ['Owner prefix policy', 'tests/ownerPrefixPolicy.test.js'],
  ['Unknown prefix command guard', '--test', 'tests/unknownPrefixCommand.test.js'],
  ['AFK prefix dispatcher', '--test', 'tests/afkPrefixDispatcher.test.js'],
  ['AFK command handler syntax', '--check', 'src/modules/afk.js'],
  ['AFK dispatcher syntax', '--check', 'src/modules/commandHandler.js'],
  ['Emoji and sticker steal input', '--test', 'tests/stealInput.test.js'],
  ['Emoji and sticker steal module syntax', '--check', 'src/modules/steal.js'],
  ['Tickets', 'tests/tickets.test.js'],
  ['Command execution contract', 'tests/commandExecutionContract.test.js'],
  ['Prefix reply notification policy', '--test', 'tests/prefixReplyNotifications.test.js'],
  ['Phone database browser syntax', '--check', 'public/phone-database.js'],
  ['Phone sync', 'tests/phoneSync.test.js'],
  ['Phone sync module syntax', '--check', 'src/modules/phoneSync.js'],
  ['Reaction-role reliability', '--test', 'tests/reactionRoleReliability.test.js'],
  ['Reaction-role reconciliation', '--test', 'tests/reactionRoleReconciliation.test.js'],
  ['Music audio profiles', '--test', 'tests/musicAudioProfiles.test.js'],
  ['Premium audio quality policy', '--test', 'tests/audioQuality.test.js'],
  ['Leveling control panel', '--test', 'tests/levelingControlPanel.test.js'],
  ['Leveling module syntax', '--check', 'src/modules/leveling.js'],
  ['Suspicious-account monitor syntax', '--check', 'src/modules/susAccount.js'],
  ['Dashboard audit trail', '--test', 'tests/auditTrail.test.js'],
  ['Backend URL policy', '--test', 'tests/backendUrlPolicy.test.js'],
  ['Frontend DOM policy', '--test', 'tests/frontendDomPolicy.test.js'],
  ['Pages entry proxy policy', '--test', 'tests/pagesProxy.test.js'],
  ['Server-only moderation emoji IDs', '--test', 'tests/moderationEmojis.test.js'],
  ['Global Starry embed and component emoji policy', '--test', 'tests/starryDiscordUi.test.js'],
  ['Prefix moderation mention and user ID resolution', '--test', 'tests/moderationTarget.test.js'],
  ['Starry feature embed emojis', '--test', 'tests/starryEmbedEmojis.test.js'],
  ['Prefix moderation confirmations', '--test', 'tests/prefixModConfirm.test.js'],
  ['Wick moderation confirmations', '--test', 'tests/moderationConfirm.test.js'],
  ['Moderation panel buttons', '--test', 'tests/modPanelActions.test.js'],
  ['Website redesign contracts', '--test', 'tests/websiteRedesign.test.js'],
  ['Production health readiness', '--test', 'tests/healthReadiness.test.js'],
  ['Health state util syntax', '--check', 'src/utils/healthState.js'],
  ['Ambient visual removal', '--test', 'tests/ambientVisualRemoval.test.js'],
  ['Role restore system', '--test', 'tests/roleRestore.test.js'],
  ['Role restore tracker syntax', '--check', 'src/modules/roleRestoreTracker.js'],
  ['Removed role log model syntax', '--check', 'src/models/RemovedRoleLog.js'],
  ['Restore roles command syntax', '--check', 'src/commands/moderation/restore-roles.js'],
  ['Audit trail util syntax', '--check', 'src/utils/auditTrail.js'],
  ['Audit event model syntax', '--check', 'src/models/AuditEvent.js'],
  ['Dashboard server syntax', '--check', 'src/modules/dashboardServer.js'],
  ['Dashboard HTML output security', '--test', 'tests/htmlSecurity.test.js'],
  ['Dashboard HTML security helper syntax', '--check', 'src/utils/htmlSecurity.js'],
  ['Workspace audit page syntax', '--check', 'public/workspace.js'],
  ['Suspicious-member monitoring policy', '--test', 'tests/susAccountMonitoring.test.js'],
  ['Slash command deployment syntax', '--check', 'deploy-commands.js']
];

const timeoutMs = Number(process.env.TEST_SUITE_TIMEOUT_MS) || 60000;
let passed = 0;

// Run node:test suites in-process (--experimental-test-isolation=none) when
// the runtime supports it: the default child-process isolation mode
// intermittently fails with "Unable to deserialize cloned data due to invalid
// or unsupported version" inside node:internal/test_runner/runner (a Node
// test-runner IPC bug), which produced random CI failures on otherwise
// passing suites. In-process isolation removes the IPC hop entirely.
const noIsolationProbe = spawnSync(process.execPath, ['--experimental-test-isolation=none', '-e', 'process.exit(0)'], { windowsHide: true });
const testIsolationArgs = noIsolationProbe.status === 0 ? ['--experimental-test-isolation=none'] : [];

for (const [name, ...args] of suites) {
  const nodeArgs = args[0] === '--test' ? ['--test', ...testIsolationArgs, ...args.slice(1)] : args;
  console.log('\n===== START: ' + name + ' =====');
  const started = Date.now();
  const result = spawnSync(process.execPath, nodeArgs, { stdio: 'inherit', env: { ...process.env, STARRY_DISABLE_STREAM_RESOLVER: '1' }, timeout: timeoutMs, windowsHide: true });
  const elapsed = ((Date.now() - started) / 1000).toFixed(1);
  if (result.error || result.status !== 0) {
    if (result.error && result.error.code === 'ETIMEDOUT') console.error('\nFAILED: ' + name + ' exceeded ' + (timeoutMs / 1000) + 's and was terminated.');
    else { console.error('\nFAILED: ' + name + ' (exit=' + result.status + ', signal=' + (result.signal || 'none') + ')'); if (result.error) console.error(result.error); }
    process.exit(1);
  }
  passed += 1;
  console.log('===== PASS: ' + name + ' (' + elapsed + 's) =====');
}
console.log('\nAll ' + passed + ' deterministic verification suites passed.');
