import type { Profile } from "./types";
/**
 * Parses a binary lipsync profile from a given ArrayBuffer.
 *
 * @param buffer The ArrayBuffer containing the binary lipsync profile
 * @returns {Profile}
 */
export declare function parseBinaryProfile(buffer: ArrayBuffer): Profile;
