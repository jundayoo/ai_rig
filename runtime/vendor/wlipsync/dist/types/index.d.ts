import type { Profile } from "./types.js";
import { WLipSyncAudioNode } from "./audio-node.js";
/**
 * Creates a WLipSyncAudioNode for a given audio context and profile.
 * This method should always be used to construct the nodes, as it ensures
 * the library is properly initialized.
 *
 * @param audioContext The AudioContext to create the node in
 * @param profile The lipsync profile to use for the node
 * @returns {Promise<WLipSyncAudioNode>}
 */
export declare function createWLipSyncNode(audioContext: AudioContext, profile: Profile): Promise<WLipSyncAudioNode>;
export type * from './types.js';
export * from './parse.js';
export { configuration, WLipSyncAudioNode } from './audio-node.js';
