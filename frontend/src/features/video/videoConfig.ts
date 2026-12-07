// The state of a video config form (US-11, US-19); its own file for fast refresh.
export interface VideoConfig {
  prompt: string;
  model: string | undefined;
}

export const EMPTY_VIDEO_CONFIG: VideoConfig = { prompt: "", model: undefined };
