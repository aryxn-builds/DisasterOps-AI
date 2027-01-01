import type { NextConfig } from "next";

const hosted = process.env.SIM_HOSTED === "1";
const config: NextConfig = {
  ...(hosted ? { pageExtensions: ["hosted.ts", "ts", "tsx"] } : { output: "export" }),
  env: { NEXT_PUBLIC_SIM_HOSTED: hosted ? "1" : "0" },
  devIndicators: false,
};

export default config;
