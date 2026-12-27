/**
 * Asistente Íbero UJA — loader for host pages (framework-free IIFE).
 * Entry point only; the logic lives in ./core so it can be tested.
 */
import { boot } from "./core";

boot(document.currentScript as HTMLScriptElement | null);
