import type { Profile } from "./types";
export declare let configuration: {
    wasmModule: WebAssembly.Module | undefined;
};
/**
 * The AudioNode that performs the lip sync logic. The volume and viseme weights
 * can be read through the `volume` and `weights` properties.
 *
 * NOTE: This node itself does not generate any output. For simultaneous
 * lipsync processing and audio playback, connect the source node to this node
 * _and_ to the desired sink node(s).
 */
export declare class WLipSyncAudioNode extends AudioWorkletNode {
    private openCloseVelocity;
    private lastTimestamp;
    private weightVelocities;
    /**
     * Configurable lower bound for the volume. Anything at or below this
     * value will be treated as silence.
     *
     * NOTE: This is in log10(RMS)
     * @default -2.5
     */
    minVolume: number;
    /**
     * Configurable upper bound for the volume. Anything at or above this
     * value won't result in increased volume or viseme weight scores.
     *
     * NOTE: This is in log10(RMS)
     * @default -1.5
     */
    maxVolume: number;
    /**
     * Smoothing term used to configure the smooth damping that is applied
     * to both the output volume and viseme weights. Higher values result
     * in smoother changes, whereas lower values result in quicker changes.
     *
     * @default 0.05
     */
    smoothness: number;
    /**
     * The latest recorded volume in the range [0-1].
     * Both bounds are determined by `minVolume` and `maxVolume`.
     */
    volume: number;
    /**
     * Latest recorded weights per viseme. The values are in the range [0-1]
     * and smooth damping is applied over time, controlled by the `smoothness`
     * property.
     *
     * NOTE: This is purely an output of the node, mutating this property has no
     *       effect and will get overwritten during the next update.
     */
    readonly weights: Record<string, number>;
    constructor(context: BaseAudioContext, profile: Profile, wasmModule?: WebAssembly.Module | undefined);
    private onMessage;
    get blockSize(): number;
    set blockSize(value: number);
}
