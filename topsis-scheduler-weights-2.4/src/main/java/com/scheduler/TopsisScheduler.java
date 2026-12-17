package com.scheduler;

import io.kubernetes.client.openapi.ApiClient;
import io.kubernetes.client.openapi.ApiException;
import io.kubernetes.client.openapi.apis.CoreV1Api;
import io.kubernetes.client.openapi.models.*;
import io.kubernetes.client.util.Config;
import io.kubernetes.client.custom.Quantity;
import io.kubernetes.client.custom.V1Patch;
import io.kubernetes.client.util.ClientBuilder;
import io.kubernetes.client.openapi.models.CoreV1Event;
import io.kubernetes.client.openapi.models.V1EventSource;

import java.io.IOException;
import java.io.InputStream;
import java.util.*;
import java.util.logging.Level;
import java.util.logging.LogManager;
import java.util.logging.Logger;
import java.util.stream.Collectors;
import java.time.Instant;
import java.time.Duration;

/**
 * A Kubernetes Pod scheduler that implements the TOPSIS (Technique for Order of
 * Preference by Similarity to Ideal Solution) multi-criteria decision-making
 * method to optimize pod placement based on multiple criteria.
 * 
 * This scheduler considers factors such as: - Execution time - Energy
 * consumption - Available CPU cores - Available memory - Resource balance
 * 
 * The scheduler runs as a standalone Java application and interacts with the
 * Kubernetes API to find unscheduled pods and bind them to appropriate nodes.
 */
public class TopsisScheduler {
	private static final Logger logger = Logger.getLogger(TopsisScheduler.class.getName());
	private static CoreV1Api api; // Kubernetes API client for core resources

	// IMPROVED 1: how often to check for new pods. The original code always slept
	// 10 seconds. Now it is a setting (POLL_INTERVAL_MS), 1 second by default.
	private static final long POLL_INTERVAL_MS = Long
			.parseLong(System.getenv().getOrDefault("POLL_INTERVAL_MS", "1000"));

	// IMPROVED 2: the active pods on each node, read ONCE per scheduling cycle.
	// The original code asked Kubernetes for this again for every node, twice,
	// for every pod it scheduled.
	private static Map<String, List<V1Pod>> activePodsByNode = null;

	// WEIGHTS 2.1: the five TOPSIS weights now come from a ConfigMap instead of
	// being fixed at 0.2 in the code. The scheduler reads the ConfigMap at the
	// start of every cycle that has pods to place, checks the numbers, and falls
	// back to the last good weights (or 0.2 each) if something is wrong.
	private static final String WEIGHTS_CONFIGMAP = System.getenv().getOrDefault("WEIGHTS_CONFIGMAP",
			"reasonpod-weights");
	private static final String WEIGHTS_NAMESPACE = System.getenv().getOrDefault("WEIGHTS_NAMESPACE",
			"kube-system");
	// Same order as the columns of the decision matrix in topsisSchedule()
	private static final String[] CRITERIA = { "execution_time", "energy", "free_cpu", "free_memory", "balance" };
	private static final double[] DEFAULT_WEIGHTS = { 0.2, 0.2, 0.2, 0.2, 0.2 };
	private static double[] currentWeights = DEFAULT_WEIGHTS.clone();
	private static double[] lastGoodWeights = null;
	private static String weightsSource = "default"; // configmap, last-good or default
	private static String weightsVersion = "none";
	private static String lastWeightsKey = "";

	// WEIGHTS 2.1: timing. Raw timestamps are wall clock (epoch ms) so they can be
	// lined up with Kubernetes events. Durations use System.nanoTime(), which is a
	// high resolution clock, so values under 1 ms are not rounded to 0.
	private static final Map<String, Long> firstSeenMs = new HashMap<>(); // pod uid -> first time seen
	private static final Map<String, Integer> attempts = new HashMap<>(); // pod uid -> tries so far
	// WEIGHTS 2.3: pods already marked Unschedulable (status + event), and why the last
	// filter found no node, e.g. "0/3 nodes are available: 1 cordoned, 2 insufficient resources"
	private static final Set<String> markedUnschedulable = new HashSet<>();
	private static String lastFilterSummary = "";
	// WEIGHTS 2.3: log a WAIT line on the 1st try and then only every 30 tries (was every 1 s cycle,
	// which filled the log so fast under load that Kubernetes rotated it and TIMING lines were lost)
	private static final int WAIT_LOG_EVERY = 30;
	private static double lastClusterReadMs = 0.0;
	private static double lastNodesReadMs = 0.0;
	private static double lastWeightsReadMs = 0.0;
	private static long lastWeightsCheckMs = 0L;

	/**
	 * Class to track scheduling metrics for each pod. These metrics are used for
	 * performance analysis and are stored as pod annotations.
	 */
	private static class SchedulingMetrics {
		private final String podName;
		private final Duration totalTime; // Total time taken for scheduling
		private final Duration topsisTime; // Time spent in TOPSIS calculation
		private final Duration bindingTime; // Time spent binding the pod to a node
		private final double energyConsumedJoules; // Estimated energy consumption

		/**
		 * Constructor for SchedulingMetrics.
		 * 
		 * @param podName              Pod name
		 * @param totalTime            Total scheduling time
		 * @param topsisTime           Time spent in TOPSIS calculation
		 * @param bindingTime          Time spent binding pod to node
		 * @param energyConsumedJoules Estimated energy consumption in Joules
		 */
		public SchedulingMetrics(String podName, Duration totalTime, Duration topsisTime, Duration bindingTime,
				double energyConsumedJoules) {
			this.podName = podName;
			this.totalTime = totalTime;
			this.topsisTime = topsisTime;
			this.bindingTime = bindingTime;
			this.energyConsumedJoules = energyConsumedJoules;
		}

		/**
		 * Logs all scheduling metrics to the logger.
		 */
		public void logMetrics() {
			double energyKilojoules = energyConsumedJoules / 1000.0;

			logger.info(String.format("Pod %s scheduling metrics:", podName));
			// WEIGHTS 2.1: 3 decimals (was whole ms, so most values showed as 0)
			logger.info(String.format(Locale.ROOT, "- Total scheduling time: %.3f ms", toMs(totalTime)));
			logger.info(String.format(Locale.ROOT, "- TOPSIS calculation time: %.3f ms", toMs(topsisTime)));
			logger.info(String.format(Locale.ROOT, "- Binding time: %.3f ms", toMs(bindingTime)));
			logger.info(String.format("- Energy consumption: %.4f kJ", energyKilojoules));
		}
	}

	/**
	 * Main method to run the TOPSIS scheduler. Sets up the Kubernetes client and
	 * runs the scheduling loop.
	 * 
	 * @param args Command line arguments (not used)
	 * @throws IOException If there's an error with I/O operations
	 */
	public static void main(String[] args) throws IOException {
		try {
			// Load logging configuration
			InputStream loggingConfigStream = TopsisScheduler.class.getClassLoader()
					.getResourceAsStream("logging.properties");
			if (loggingConfigStream != null) {
				LogManager.getLogManager().readConfiguration(loggingConfigStream);
				logger.info("Logging configuration loaded successfully");
			} else {
				logger.warning("Could not find logging.properties file");
			}

			logger.info("Initializing TOPSIS Scheduler...");

			// Initialize Kubernetes API client
			ApiClient client = ClientBuilder.cluster().build();
			client.setConnectTimeout(60000); // 60 seconds connection timeout
			client.setReadTimeout(60000); // 60 seconds read timeout
			api = new CoreV1Api(client);

			logger.info("Kubernetes client initialized successfully");
			logger.info(String.format("Weights come from ConfigMap %s/%s (criteria order: %s)", WEIGHTS_NAMESPACE,
					WEIGHTS_CONFIGMAP, String.join(", ", CRITERIA)));
			refreshWeights(api);

			// Main scheduling loop
			while (true) {
				try {
					logger.info("Starting scheduling cycle");
					// Get all pods that need scheduling
					// IMPROVED 2: one request gets the pods to schedule AND what is running on each node
					List<V1Pod> unscheduledPods = refreshCluster(api);

					if (!unscheduledPods.isEmpty()) {
						logger.info(String.format("Found %d unscheduled pods", unscheduledPods.size()));
						// Get all available nodes for scheduling
						long nodesStartNs = System.nanoTime();
						List<V1Node> nodes = getAvailableNodes(api);
						lastNodesReadMs = msSince(nodesStartNs);

						if (nodes.isEmpty()) {
							logger.warning("No available nodes found in the cluster");
							continue;
						}

						logger.info(String.format("Found %d available nodes for scheduling", nodes.size()));

						// WEIGHTS 2.1: read the weights once for this cycle
						refreshWeights(api);

						// Process each unscheduled pod
						for (V1Pod pod : unscheduledPods) {
							String podName = pod.getMetadata().getName();
							String uid = pod.getMetadata().getUid();
							int attempt = attempts.merge(uid, 1, Integer::sum);
							try {
								// Track scheduling start time (wall clock for the trace, nanoTime for durations)
								long decisionStartMs = System.currentTimeMillis();
								long decisionStartNs = System.nanoTime();
								Instant schedulingStart = Instant.now();
								logger.info(String.format("Starting scheduling process for pod: %s at %s",
										podName, schedulingStart));

								// Run TOPSIS algorithm to find the best node (filter + TOPSIS math)
								TopsisResult result = topsisSchedule(nodes, pod);
								String bestNode = result.getSelectedNode();
								double energyEstimate = result.getEstimatedEnergy();

								// Track binding start time
								long bindingStartNs = System.nanoTime();
								double decisionMs = (bindingStartNs - decisionStartNs) / 1_000_000.0;
								logger.info(String.format("TOPSIS calculation completed for pod %s in %.3f ms",
										podName, decisionMs));

								// WEIGHTS 2.1: binding and the event are timed separately
								double[] bindTimes = bindPodToNode(api, pod, bestNode);
								long boundMs = System.currentTimeMillis();

								// IMPROVED 2: remember the pod we just placed, so the next pod in this
								// cycle sees the updated free resources without asking Kubernetes again
								activePodsByNode.computeIfAbsent(bestNode, k -> new ArrayList<>()).add(pod);

								// Calculate timing metrics
								long schedulingEndNs = System.nanoTime();
								Duration totalTime = Duration.ofNanos(schedulingEndNs - decisionStartNs);
								Duration topsisTime = Duration.ofNanos(bindingStartNs - decisionStartNs);
								Duration bindingTime = Duration.ofNanos(schedulingEndNs - bindingStartNs);

								// Log metrics using our metrics class
								SchedulingMetrics metrics = new SchedulingMetrics(podName, totalTime, topsisTime,
										bindingTime, energyEstimate);
								metrics.logMetrics();

								// Store metrics in pod annotations for later retrieval
								long annotateStartNs = System.nanoTime();
								storeSchedulingMetrics(pod, metrics, result, firstSeenMs.getOrDefault(uid, -1L),
										boundMs);
								double annotateMs = msSince(annotateStartNs);

								// WEIGHTS 2.1: one line per pod with every raw timestamp and duration
								logger.info(String.format(Locale.ROOT,
										"TIMING pod=%s uid=%s node=%s submitted_ms=%d created_ms=%d first_seen_ms=%d "
												+ "decision_start_ms=%d bound_ms=%d attempts=%d cluster_read_ms=%.3f "
												+ "nodes_read_ms=%.3f weights_read_ms=%.3f filter_ms=%.3f topsis_ms=%.3f "
												+ "bind_ms=%.3f event_ms=%.3f annotate_ms=%.3f weights=%s "
												+ "weights_source=%s weights_version=%s",
										podName, uid, bestNode, submittedMs(pod), createdMs(pod),
										firstSeenMs.getOrDefault(uid, -1L), decisionStartMs, boundMs, attempt,
										lastClusterReadMs, lastNodesReadMs, lastWeightsReadMs, result.getFilterMs(),
										result.getTopsisMs(), bindTimes[0], bindTimes[1], annotateMs,
										weightsText(result.getWeights()), weightsSource, weightsVersion));

							} catch (ApiException e) {
								if (e.getMessage() != null && e.getMessage().startsWith("No nodes have sufficient")) {
									// WEIGHTS 2.1: normal when the cluster is full. One short line, no stack trace.
									// WEIGHTS 2.3: only on the 1st try and then every WAIT_LOG_EVERY tries, and
									// mark the pod Unschedulable (status + event) once, so kubectl shows why.
									if (attempt == 1 || attempt % WAIT_LOG_EVERY == 0) {
										logger.warning(String.format("WAIT pod=%s attempts=%d reason=%s", podName,
												attempt, e.getMessage()));
									}
									if (markedUnschedulable.add(uid)) {
										markUnschedulable(api, pod, lastFilterSummary);
									}
								} else {
									logger.log(Level.SEVERE, String.format("Failed to schedule pod %s: %s", podName,
											e.getMessage()), e);
								}
							} catch (Exception e) {
								logger.log(Level.SEVERE, String.format("Failed to schedule pod %s: %s", podName,
										e.getMessage()), e);
							}
						}
					} else {
						logger.fine("No unscheduled pods found");
						// WEIGHTS 2.1: when idle, still check the weights every 10 s, so a
						// changed or bad ConfigMap shows up in the log right away
						if (System.currentTimeMillis() - lastWeightsCheckMs >= 10_000) {
							refreshWeights(api);
						}
					}

					// Wait before next scheduling cycle
					// IMPROVED 1: configurable check interval (was a fixed 10 seconds)
					logger.fine(String.format("Sleeping for %d ms before next scheduling cycle", POLL_INTERVAL_MS));
					Thread.sleep(POLL_INTERVAL_MS);

				} catch (InterruptedException e) {
					logger.warning("Scheduler interrupted: " + e.getMessage());
					Thread.currentThread().interrupt();
					break;
				} catch (ApiException e) {
					logger.severe("Kubernetes API error: " + e.getMessage());
					logger.severe("Response Body: " + e.getResponseBody());
					Thread.sleep(30000); // Longer sleep on API error
				} catch (Exception e) {
					logger.severe("Unexpected error: " + e.getMessage());
					Thread.sleep(30000);
				}
			}
		} catch (Exception e) {
			logger.severe("Fatal error in scheduler: " + e.getMessage());
			System.exit(1); // Exit with error code
		}
	}

	// ------------------------------------------------------------------
	// WEIGHTS 2.1: reading and checking the weights
	// ------------------------------------------------------------------

	/**
	 * Reads the weights ConfigMap and updates currentWeights. Never throws: if the
	 * ConfigMap is missing or the numbers are bad, it keeps the last good weights,
	 * or uses 0.2 each if there never were good weights.
	 *
	 * Expected ConfigMap data (one key per criterion, any non-negative numbers;
	 * they are scaled so they add up to 1):
	 *   execution_time, energy, free_cpu, free_memory, balance, version (optional)
	 */
	private static void refreshWeights(CoreV1Api api) {
		long startNs = System.nanoTime();
		String problem = null;
		double[] parsed = null;
		String version = "none";
		try {
			V1ConfigMap cm = api.readNamespacedConfigMap(WEIGHTS_CONFIGMAP, WEIGHTS_NAMESPACE, null);
			Map<String, String> data = cm.getData();
			if (data != null && data.containsKey("version")) {
				version = data.get("version").trim();
			} else if (cm.getMetadata() != null && cm.getMetadata().getResourceVersion() != null) {
				version = "rv" + cm.getMetadata().getResourceVersion();
			}
			parsed = parseWeights(data);
		} catch (ApiException e) {
			problem = e.getCode() == 404 ? "ConfigMap not found" : "API error " + e.getCode() + ": " + e.getMessage();
		} catch (IllegalArgumentException e) {
			problem = e.getMessage();
		}

		if (parsed != null) {
			currentWeights = parsed;
			lastGoodWeights = parsed.clone();
			weightsSource = "configmap";
			weightsVersion = version;
		} else if (lastGoodWeights != null) {
			currentWeights = lastGoodWeights.clone();
			weightsSource = "last-good";
		} else {
			currentWeights = DEFAULT_WEIGHTS.clone();
			weightsSource = "default";
			weightsVersion = "none";
		}
		lastWeightsReadMs = msSince(startNs);
		lastWeightsCheckMs = System.currentTimeMillis();

		// Log only when something changes, so the log does not fill up every second
		String key = weightsText(currentWeights) + "|" + weightsSource + "|" + weightsVersion + "|" + problem;
		if (!key.equals(lastWeightsKey)) {
			lastWeightsKey = key;
			if (problem != null) {
				logger.warning(String.format("WEIGHTS rejected (%s). Using %s weights %s", problem, weightsSource,
						weightsText(currentWeights)));
			}
			logger.info(String.format(Locale.ROOT,
					"WEIGHTS in use: %s source=%s version=%s read_ms=%.3f at=%d (order: %s)",
					weightsText(currentWeights), weightsSource, weightsVersion, lastWeightsReadMs,
					System.currentTimeMillis(), String.join(",", CRITERIA)));
		}
	}

	/**
	 * Checks the five weights: all present, real numbers, not negative, and not all
	 * zero. Then scales them so they add up to exactly 1.
	 */
	private static double[] parseWeights(Map<String, String> data) {
		if (data == null) {
			throw new IllegalArgumentException("ConfigMap has no data");
		}
		double[] w = new double[CRITERIA.length];
		double sum = 0.0;
		for (int i = 0; i < CRITERIA.length; i++) {
			String raw = data.get(CRITERIA[i]);
			if (raw == null) {
				throw new IllegalArgumentException("missing weight '" + CRITERIA[i] + "'");
			}
			double value;
			try {
				value = Double.parseDouble(raw.trim());
			} catch (NumberFormatException e) {
				throw new IllegalArgumentException("weight '" + CRITERIA[i] + "' is not a number: " + raw);
			}
			if (Double.isNaN(value) || Double.isInfinite(value) || value < 0) {
				throw new IllegalArgumentException("weight '" + CRITERIA[i] + "' must be a number >= 0: " + raw);
			}
			w[i] = value;
			sum += value;
		}
		if (sum <= 0) {
			throw new IllegalArgumentException("weights add up to 0");
		}
		for (int i = 0; i < w.length; i++) {
			w[i] = w[i] / sum;
		}
		return w;
	}

	private static String weightsText(double[] w) {
		StringBuilder sb = new StringBuilder();
		for (int i = 0; i < w.length; i++) {
			if (i > 0) {
				sb.append(',');
			}
			sb.append(String.format(Locale.ROOT, "%.4f", w[i]));
		}
		return sb.toString();
	}

	// WEIGHTS 2.1: small timing helpers
	private static double msSince(long startNs) {
		return (System.nanoTime() - startNs) / 1_000_000.0;
	}

	private static double toMs(Duration d) {
		return d.toNanos() / 1_000_000.0;
	}

	/** Time the test runner submitted the job, if it put it on the pod (epoch ms), else -1. */
	private static long submittedMs(V1Pod pod) {
		Map<String, String> ann = pod.getMetadata().getAnnotations();
		if (ann != null && ann.containsKey("reasonpod/submitted-ms")) {
			try {
				return Long.parseLong(ann.get("reasonpod/submitted-ms").trim());
			} catch (NumberFormatException e) {
				return -1L;
			}
		}
		return -1L;
	}

	/** Pod creation time from Kubernetes (only whole seconds), epoch ms, else -1. */
	private static long createdMs(V1Pod pod) {
		if (pod.getMetadata().getCreationTimestamp() == null) {
			return -1L;
		}
		return pod.getMetadata().getCreationTimestamp().toInstant().toEpochMilli();
	}

	/**
	 * Stores scheduling metrics as annotations on the pod. This allows for later
	 * analysis of scheduling performance.
	 * 
	 * @param pod     The pod to annotate
	 * @param metrics The scheduling metrics to store
	 */
	private static void storeSchedulingMetrics(V1Pod pod, SchedulingMetrics metrics, TopsisResult result,
			long firstSeen, long boundMs) {
		try {
			// WEIGHTS 2.1: same keys as before (now with 3 decimals), plus the weights
			// used and the raw timestamps, so every placement can be traced afterwards
			Map<String, String> annotations = new LinkedHashMap<>();
			annotations.put("scheduler.metrics.totalTimeMs", String.format(Locale.ROOT, "%.3f", toMs(metrics.totalTime)));
			annotations.put("scheduler.metrics.topsisTimeMs", String.format(Locale.ROOT, "%.3f", toMs(metrics.topsisTime)));
			annotations.put("scheduler.metrics.bindingTimeMs",
					String.format(Locale.ROOT, "%.3f", toMs(metrics.bindingTime)));
			annotations.put("scheduler.metrics.energyKJ",
					String.format(Locale.ROOT, "%.4f", metrics.energyConsumedJoules / 1000.0));
			annotations.put("reasonpod/weights", weightsText(result.getWeights()));
			annotations.put("reasonpod/weights-source", weightsSource);
			annotations.put("reasonpod/weights-version", weightsVersion);
			annotations.put("reasonpod/closeness", String.format(Locale.ROOT, "%.6f", result.getRelativeCloseness()));
			annotations.put("reasonpod/ranking", result.getRankingText());
			annotations.put("reasonpod/first-seen-ms", String.valueOf(firstSeen));
			annotations.put("reasonpod/bound-ms", String.valueOf(boundMs));

			// WEIGHTS 2.2: FIX. The old code sent a merge-style body {"metadata":...},
			// but patchNamespacedPod sends it as a JSON Patch, so Kubernetes rejected it
			// every time and no annotation was ever saved (seen since the old image).
			// Now we send a real JSON Patch: a list of "add" operations. In a JSON Patch
			// path, "/" inside a key is written as "~1" and "~" as "~0".
			StringBuilder json = new StringBuilder("[");
			if (pod.getMetadata().getAnnotations() == null) {
				json.append("{\"op\":\"add\",\"path\":\"/metadata/annotations\",\"value\":{}},");
			}
			boolean first = true;
			for (Map.Entry<String, String> entry : annotations.entrySet()) {
				if (!first) {
					json.append(',');
				}
				String key = entry.getKey().replace("~", "~0").replace("/", "~1");
				json.append("{\"op\":\"add\",\"path\":\"/metadata/annotations/").append(key)
						.append("\",\"value\":\"").append(entry.getValue()).append("\"}");
				first = false;
			}
			json.append("]");
			V1Patch patch = new V1Patch(json.toString());

			// Apply the patch to the pod
			api.patchNamespacedPod(pod.getMetadata().getName(), pod.getMetadata().getNamespace(), patch, null, null,
					null, null, null);

			logger.info(String.format("Stored scheduling metrics in pod %s annotations", pod.getMetadata().getName()));
		} catch (ApiException e) {
			logger.warning(String.format("Failed to store metrics in pod annotations: %s %s", e.getMessage(),
					e.getResponseBody()));
		}
	}

	/**
	 * Retrieves all unscheduled pods that should be scheduled by this scheduler.
	 * Only considers pods with schedulerName set to "topsis-scheduler".
	 * 
	 * @param api Kubernetes API client
	 * @return List of unscheduled pods
	 * @throws ApiException If there's an error calling the Kubernetes API
	 */
	/**
	 * IMPROVED 2 and 3: reads every pod ONCE per scheduling cycle. Returns the pods
	 * waiting for topsis-scheduler, and saves which ACTIVE pods (Running or Pending)
	 * are on each node. Finished pods are not counted, because they no longer use
	 * any CPU or memory. (The original code counted finished pods as still using
	 * resources in one place, but not in another.)
	 */
	private static List<V1Pod> refreshCluster(CoreV1Api api) throws ApiException {
		long startNs = System.nanoTime();
		V1PodList podList = api.listPodForAllNamespaces(null, null, null, null, null, null, null, null, null, null);

		long readDoneMs = System.currentTimeMillis();

		Map<String, List<V1Pod>> byNode = new HashMap<>();
		List<V1Pod> unscheduled = new ArrayList<>();
		Set<String> waitingUids = new HashSet<>();
		for (V1Pod pod : podList.getItems()) {
			String nodeName = pod.getSpec().getNodeName();
			String phase = pod.getStatus() != null ? pod.getStatus().getPhase() : null;
			if (nodeName == null) {
				if ("topsis-scheduler".equals(pod.getSpec().getSchedulerName())) {
					unscheduled.add(pod);
					// WEIGHTS 2.1: remember the first cycle that saw this pod (queue wait ends here)
					String uid = pod.getMetadata().getUid();
					waitingUids.add(uid);
					firstSeenMs.putIfAbsent(uid, readDoneMs);
				}
			} else if ("Running".equals(phase) || "Pending".equals(phase)) {
				byNode.computeIfAbsent(nodeName, k -> new ArrayList<>()).add(pod);
			}
		}
		activePodsByNode = byNode;
		// WEIGHTS 2.1: forget pods that were placed or deleted, so the maps do not grow
		firstSeenMs.keySet().retainAll(waitingUids);
		attempts.keySet().retainAll(waitingUids);
		markedUnschedulable.retainAll(waitingUids); // WEIGHTS 2.3

		lastClusterReadMs = msSince(startNs);
		logger.info(String.format(Locale.ROOT,
				"Read cluster once: %d pods waiting for topsis-scheduler, %d nodes with active pods, in %.3f ms",
				unscheduled.size(), byNode.size(), lastClusterReadMs));
		return unscheduled;
	}

	private static List<V1Pod> getUnscheduledPods(CoreV1Api api) throws ApiException {
		Instant start = Instant.now();
		logger.info("Searching for unscheduled pods...");

		// Get all pods across all namespaces
		V1PodList podList = api.listPodForAllNamespaces(null, null, null, null, null, null, null, null, null, null);

		// Filter for unscheduled pods with topsis-scheduler as scheduler name
		List<V1Pod> unscheduledPods = podList.getItems().stream()
				.filter(pod -> pod.getSpec().getNodeName() == null && pod.getSpec().getSchedulerName() != null
						&& pod.getSpec().getSchedulerName().equals("topsis-scheduler"))
				.collect(Collectors.toList());

		Duration duration = Duration.between(start, Instant.now());
		logger.info(String.format("Found %d pods with scheduler name 'topsis-scheduler' in %d ms",
				unscheduledPods.size(), duration.toMillis()));
		return unscheduledPods;
	}

	/**
	 * Retrieves all available nodes in the cluster. Only considers nodes with Ready
	 * condition set to True.
	 * 
	 * @param api Kubernetes API client
	 * @return List of available nodes
	 * @throws ApiException If there's an error calling the Kubernetes API
	 */
	private static List<V1Node> getAvailableNodes(CoreV1Api api) throws ApiException {
		Instant start = Instant.now();
		logger.info("Getting available nodes...");

		// Get all nodes in the cluster
		V1NodeList nodeList = api.listNode(null, null, null, null, null, null, null, null, null, null);

		// Filter for nodes with Ready condition = True
		List<V1Node> availableNodes = nodeList.getItems().stream()
				.filter(node -> node.getStatus().getConditions().stream().anyMatch(
						condition -> condition.getType().equals("Ready") && condition.getStatus().equals("True")))
				.collect(Collectors.toList());

		Duration duration = Duration.between(start, Instant.now());
		logger.info(String.format("Found %d ready nodes in %d ms", availableNodes.size(), duration.toMillis()));
		return availableNodes;
	}

	/**
	 * Parses Kubernetes resource quantities (like CPU and memory) to double values.
	 * Handles various formats and units (m, Ki, Mi, Gi, etc.)
	 * 
	 * @param quantity The resource quantity to parse
	 * @return The parsed value as a double
	 */
	private static double parseQuantity(Quantity quantity) {
		if (quantity == null) {
			return 0.0;
		}

		try {
			// For CPU resources, use the Number value directly
			if (quantity.getFormat().equals("DecimalSI")) {
				return quantity.getNumber().doubleValue();
			}

			String value = quantity.toSuffixedString();
			logger.fine("Parsing quantity: " + value);

			// Handle CPU millicores (e.g., "100m" = 0.1 CPU)
			if (value.endsWith("m")) {
				return Double.parseDouble(value.substring(0, value.length() - 1)) / 1000.0;
			}

			// Extract numeric part and units
			String numericPart = value.replaceAll("[^\\d.]", "");
			double number = Double.parseDouble(numericPart);

			// Handle memory units - always convert to bytes
			// Binary units (Ki, Mi, Gi, Ti)
			if (value.endsWith("Ki")) {
				return number * 1024;
			} else if (value.endsWith("Mi")) {
				return number * 1024 * 1024;
			} else if (value.endsWith("Gi")) {
				return number * 1024 * 1024 * 1024;
			} else if (value.endsWith("Ti")) {
				return number * 1024 * 1024 * 1024 * 1024;
			}
			// Decimal units (K, M, G, T)
			else if (value.endsWith("K")) {
				return number * 1000;
			} else if (value.endsWith("M")) {
				return number * 1000 * 1000;
			} else if (value.endsWith("G")) {
				return number * 1000 * 1000 * 1000;
			} else if (value.endsWith("T")) {
				return number * 1000 * 1000 * 1000 * 1000;
			}

			// If no units, return as is
			return number;
		} catch (Exception e) {
			logger.warning(
					String.format("Failed to parse quantity '%s': %s", quantity.toSuffixedString(), e.getMessage()));
			return 0.0;
		}
	}

	/**
	 * Gets the current CPU usage on a node by summing the CPU requests of all pods
	 * on the node.
	 * 
	 * @param node The node to check
	 * @return The total CPU usage
	 * @throws ApiException If there's an error calling the Kubernetes API
	 */
	private static double getCurrentCpuUsage(V1Node node) throws ApiException {
		// Get all pods running on this node
		String nodeName = node.getMetadata().getName();
		List<V1Pod> nodePods = getPodsByNodeName(nodeName);

		// Sum up CPU requests from all pods
		return nodePods.stream().mapToDouble(pod -> getResourceRequest(pod, "cpu")).sum();
	}

	/**
	 * Gets the current memory usage on a node by summing the memory requests of all
	 * pods on the node.
	 * 
	 * @param node The node to check
	 * @return The total memory usage
	 * @throws ApiException If there's an error calling the Kubernetes API
	 */
	private static double getCurrentMemoryUsage(V1Node node) throws ApiException {
		// Get all pods running on this node
		String nodeName = node.getMetadata().getName();
		List<V1Pod> nodePods = getPodsByNodeName(nodeName);

		// Sum up memory requests from all pods
		return nodePods.stream().mapToDouble(pod -> getResourceRequest(pod, "memory")).sum();
	}

	/**
	 * Filters a list of nodes to only include those with sufficient resources to
	 * run a given pod.
	 * 
	 * @param nodes List of all available nodes
	 * @param pod   The pod to be scheduled
	 * @return Filtered list of eligible nodes
	 * @throws ApiException If there's an error calling the Kubernetes API
	 */
	/**
	 * WEIGHTS 2.3: the first NoSchedule or NoExecute taint on the node that the pod
	 * does not tolerate, or null. PreferNoSchedule is only a preference, so it is ignored.
	 * Toleration rules are the Kubernetes ones: an empty key with Exists matches every
	 * taint; Exists matches any value; Equal (the default) needs the same value; an
	 * empty toleration effect matches every effect.
	 */
	private static V1Taint firstUntoleratedTaint(V1Node node, V1Pod pod) {
		if (node.getSpec() == null || node.getSpec().getTaints() == null) {
			return null;
		}
		List<V1Toleration> tolerations = pod.getSpec() != null && pod.getSpec().getTolerations() != null
				? pod.getSpec().getTolerations()
				: Collections.emptyList();
		for (V1Taint taint : node.getSpec().getTaints()) {
			String effect = taint.getEffect();
			if (!"NoSchedule".equals(effect) && !"NoExecute".equals(effect)) {
				continue;
			}
			boolean tolerated = false;
			for (V1Toleration t : tolerations) {
				String op = t.getOperator() == null ? "Equal" : t.getOperator();
				boolean effectOk = t.getEffect() == null || t.getEffect().isEmpty() || t.getEffect().equals(effect);
				boolean keyOk;
				if (t.getKey() == null || t.getKey().isEmpty()) {
					keyOk = "Exists".equals(op);
				} else {
					keyOk = t.getKey().equals(taint.getKey()) && ("Exists".equals(op)
							|| Objects.equals(t.getValue() == null ? "" : t.getValue(),
									taint.getValue() == null ? "" : taint.getValue()));
				}
				if (keyOk && effectOk) {
					tolerated = true;
					break;
				}
			}
			if (!tolerated) {
				return taint;
			}
		}
		return null;
	}

	/** WEIGHTS 2.3: every label in the pod's nodeSelector must be on the node. */
	private static boolean matchesNodeSelector(V1Node node, V1Pod pod) {
		Map<String, String> selector = pod.getSpec() == null ? null : pod.getSpec().getNodeSelector();
		if (selector == null || selector.isEmpty()) {
			return true;
		}
		Map<String, String> labels = node.getMetadata().getLabels() == null ? Collections.emptyMap()
				: node.getMetadata().getLabels();
		for (Map.Entry<String, String> e : selector.entrySet()) {
			if (!e.getValue().equals(labels.get(e.getKey()))) {
				return false;
			}
		}
		return true;
	}

	/**
	 * WEIGHTS 2.3: FIX. Tell Kubernetes why a pod cannot be placed, like kube-scheduler:
	 * set the pod condition PodScheduled=False, reason Unschedulable, with the filter
	 * summary as the message, and create one FailedScheduling event. Done once per pod
	 * (2.2 only wrote WAIT lines in its own log, so kubectl describe showed nothing).
	 * Needs RBAC: patch pods/status (see rbac-update.yaml).
	 */
	private static void markUnschedulable(CoreV1Api api, V1Pod pod, String message) {
		String name = pod.getMetadata().getName();
		String ns = pod.getMetadata().getNamespace();
		String msg = message.replace("\\", "\\\\").replace("\"", "\\\"");
		String now = java.time.format.DateTimeFormatter.ISO_INSTANT
				.format(Instant.now().truncatedTo(java.time.temporal.ChronoUnit.SECONDS));
		String cond = String.format("{\"type\":\"PodScheduled\",\"status\":\"False\",\"reason\":\"Unschedulable\","
				+ "\"message\":\"%s\",\"lastTransitionTime\":\"%s\"}", msg, now);
		List<V1PodCondition> conds = pod.getStatus() == null ? null : pod.getStatus().getConditions();
		String op;
		if (conds == null) {
			op = "{\"op\":\"add\",\"path\":\"/status/conditions\",\"value\":[" + cond + "]}";
		} else {
			int idx = -1;
			for (int i = 0; i < conds.size(); i++) {
				if ("PodScheduled".equals(conds.get(i).getType())) {
					idx = i;
				}
			}
			op = idx >= 0 ? "{\"op\":\"replace\",\"path\":\"/status/conditions/" + idx + "\",\"value\":" + cond + "}"
					: "{\"op\":\"add\",\"path\":\"/status/conditions/-\",\"value\":" + cond + "}";
		}
		try {
			api.patchNamespacedPodStatus(name, ns, new V1Patch("[" + op + "]"), null, null, null, null, null);
		} catch (ApiException e) {
			logger.warning(String.format("Could not set Unschedulable on pod %s: %s %s", name, e.getMessage(),
					e.getResponseBody()));
		}
		try {
			CoreV1Event event = new CoreV1Event()
					.metadata(new V1ObjectMeta().name("topsis-failedscheduling-" + name + "-"
							+ UUID.randomUUID().toString().substring(0, 8)).namespace(ns))
					.type("Warning").reason("FailedScheduling").message(message)
					.involvedObject(new V1ObjectReference().kind("Pod").name(name).namespace(ns)
							.uid(pod.getMetadata().getUid()))
					.source(new V1EventSource().component("topsis-scheduler"));
			api.createNamespacedEvent(ns, event, null, null, null, null);
		} catch (ApiException e) {
			logger.warning(String.format("Could not create FailedScheduling event for pod %s: %s", name,
					e.getMessage()));
		}
		logger.info(String.format("UNSCHEDULABLE pod=%s reason=%s", name, message));
	}

	// WEIGHTS 2.4: the per-node lines in this method are logger.fine (hidden at INFO). They printed
	// about 8 lines per node, per waiting pod, every 1 s cycle (43,000 lines in 3 min on EKS), and the
	// log rotation then lost TIMING lines. TIMING, RANKING, WAIT and WEIGHTS lines stay at INFO.
	private static List<V1Node> getEligibleNodes(List<V1Node> nodes, V1Pod pod) throws ApiException {
		List<V1Node> eligibleNodes = new ArrayList<>();
		double requiredCpu = getResourceRequest(pod, "cpu");
		double requiredMemoryBytes = getResourceRequest(pod, "memory");
		double requiredMemoryMB = requiredMemoryBytes / (1024 * 1024);

		logger.fine(String.format("Pod %s resource requirements:", pod.getMetadata().getName()));
		logger.fine(String.format("- CPU: %.3f cores", requiredCpu));
		logger.fine(String.format("- Memory: %.2f MB", requiredMemoryMB));

		// WEIGHTS 2.3: count why nodes are skipped, for the Unschedulable message
		int cordoned = 0, tainted = 0, selectorMismatch = 0, noRoom = 0;

		// Check each node for eligibility
		for (V1Node node : nodes) {
			try {
				Map<String, Quantity> allocatable = node.getStatus().getAllocatable();
				String nodeName = node.getMetadata().getName();

				// WEIGHTS 2.3: FIX. Respect the same rules kube-scheduler does before looking at room:
				// a cordoned node (spec.unschedulable) gets no new pods, a NoSchedule/NoExecute taint
				// blocks pods that do not tolerate it, and the pod's nodeSelector must match the node.
				// (2.2 only checked Ready + CPU/memory, so it placed pods on cordoned and tainted nodes.)
				if (node.getSpec() != null && Boolean.TRUE.equals(node.getSpec().getUnschedulable())) {
					logger.fine(String.format("Node %s skipped: cordoned (unschedulable)", nodeName));
					cordoned++;
					continue;
				}
				V1Taint blocking = firstUntoleratedTaint(node, pod);
				if (blocking != null) {
					logger.fine(String.format("Node %s skipped: taint %s=%s:%s not tolerated", nodeName,
							blocking.getKey(), blocking.getValue(), blocking.getEffect()));
					tainted++;
					continue;
				}
				if (!matchesNodeSelector(node, pod)) {
					logger.fine(String.format("Node %s skipped: does not match the pod's nodeSelector", nodeName));
					selectorMismatch++;
					continue;
				}

				// Get node capacity
				double nodeCpu = parseQuantity(allocatable.get("cpu"));
				double nodeMemoryBytes = parseQuantity(allocatable.get("memory"));

				// Get current usage from all pods on the node
				List<V1Pod> nodePods = getPodsByNodeName(nodeName);
				double usedCpu = 0.0;
				double usedMemoryBytes = 0.0;

				// Sum resource usage from all running or pending pods
				for (V1Pod existingPod : nodePods) {
					if (existingPod.getStatus() != null && ("Running".equals(existingPod.getStatus().getPhase())
							|| "Pending".equals(existingPod.getStatus().getPhase()))) {
						usedCpu += getResourceRequest(existingPod, "cpu");
						usedMemoryBytes += getResourceRequest(existingPod, "memory");
					}
				}

				// Calculate available resources
				double availableCpu = nodeCpu - usedCpu;
				double availableMemoryBytes = nodeMemoryBytes - usedMemoryBytes;

				// Log node status
				logger.fine(String.format("\nEvaluating node %s:", nodeName));
				logger.fine(String.format("- Ready status: %s",
						node.getStatus().getConditions().stream().filter(c -> c.getType().equals("Ready")).findFirst()
								.map(c -> c.getStatus()).orElse("unknown")));
				logger.fine(String.format("- CPU: total=%.3f, used=%.3f, available=%.3f cores", nodeCpu, usedCpu,
						availableCpu));
				logger.fine(String.format("- Memory: total=%.2f, used=%.2f, available=%.2f MB",
						nodeMemoryBytes / (1024 * 1024), usedMemoryBytes / (1024 * 1024),
						availableMemoryBytes / (1024 * 1024)));

				// Check if node has enough resources
				boolean hasEnoughCpu = availableCpu >= requiredCpu;
				boolean hasEnoughMemory = availableMemoryBytes >= requiredMemoryBytes;

				if (hasEnoughCpu && hasEnoughMemory) {
					logger.fine(String.format("Node %s is eligible for pod %s", nodeName, pod.getMetadata().getName()));
					eligibleNodes.add(node);
				} else {
					noRoom++;
					logger.fine(String.format("Node %s is not eligible: insufficient resources", nodeName));
					logger.fine(String.format(
							"Required: CPU=%.3f (available %.3f), Memory=%.2f MB (available %.2f MB)", requiredCpu,
							availableCpu, requiredMemoryBytes / (1024 * 1024), availableMemoryBytes / (1024 * 1024)));
				}
			} catch (ApiException e) {
				logger.warning(String.format("Failed to check resources for node %s: %s", node.getMetadata().getName(),
						e.getMessage()));
			}
		}

		// WEIGHTS 2.3: one line that says why, in the same style as kube-scheduler
		List<String> why = new ArrayList<>();
		if (cordoned > 0) why.add(cordoned + " cordoned");
		if (tainted > 0) why.add(tainted + " had a taint the pod does not tolerate");
		if (selectorMismatch > 0) why.add(selectorMismatch + " did not match the nodeSelector");
		if (noRoom > 0) why.add(noRoom + " insufficient cpu or memory");
		lastFilterSummary = String.format("%d/%d nodes are available: %s", eligibleNodes.size(), nodes.size(),
				why.isEmpty() ? "none filtered" : String.join(", ", why));

		if (eligibleNodes.isEmpty()) {
			logger.fine("No eligible nodes found for pod " + pod.getMetadata().getName());
		} else {
			logger.fine(String.format("Found %d eligible nodes for pod %s", eligibleNodes.size(),
					pod.getMetadata().getName()));
		}

		return eligibleNodes;
	}

	/**
	 * Class to hold results from TOPSIS calculation.
	 */
	private static class TopsisResult {
		private final String selectedNode; // Name of the selected node
		private final double relativeCloseness; // TOPSIS relative closeness score
		private final double estimatedEnergy; // Estimated energy consumption
		// WEIGHTS 2.1: what was used and how long each part took
		private final double[] weights; // the five weights used for this decision
		private final String rankingText; // every node with its closeness, best first
		private final double filterMs; // checking which nodes have room
		private final double topsisMs; // the TOPSIS math itself

		public TopsisResult(String selectedNode, double relativeCloseness, double estimatedEnergy, double[] weights,
				String rankingText, double filterMs, double topsisMs) {
			this.selectedNode = selectedNode;
			this.relativeCloseness = relativeCloseness;
			this.estimatedEnergy = estimatedEnergy;
			this.weights = weights;
			this.rankingText = rankingText;
			this.filterMs = filterMs;
			this.topsisMs = topsisMs;
		}

		public double[] getWeights() {
			return weights;
		}

		public String getRankingText() {
			return rankingText;
		}

		public double getFilterMs() {
			return filterMs;
		}

		public double getTopsisMs() {
			return topsisMs;
		}

		public String getSelectedNode() {
			return selectedNode;
		}

		public double getRelativeCloseness() {
			return relativeCloseness;
		}

		public double getEstimatedEnergy() {
			return estimatedEnergy;
		}
	}

	/**
	 * Implements the TOPSIS algorithm to find the best node for a pod. TOPSIS
	 * (Technique for Order of Preference by Similarity to Ideal Solution) is a
	 * multi-criteria decision-making method.
	 * 
	 * @param nodes List of all available nodes
	 * @param pod   The pod to be scheduled
	 * @return TopsisResult containing the selected node and metrics
	 * @throws ApiException If there's an error calling the Kubernetes API
	 */
	private static TopsisResult topsisSchedule(List<V1Node> nodes, V1Pod pod) throws ApiException {
		Instant start = Instant.now();

		if (nodes.isEmpty()) {
			throw new IllegalArgumentException("No nodes available for scheduling");
		}

		// Get eligible nodes first (nodes with sufficient resources)
		// WEIGHTS 2.1: the resource check is timed on its own and always runs before
		// TOPSIS, so no weights can ever send a pod to a node without room
		long filterStartNs = System.nanoTime();
		List<V1Node> eligibleNodes = getEligibleNodes(nodes, pod);
		double filterMs = msSince(filterStartNs);
		long topsisStartNs = System.nanoTime();

		if (eligibleNodes.isEmpty()) {
			// WEIGHTS 2.3: the message now says why (cordon, taint, nodeSelector or room)
			throw new ApiException("No nodes have sufficient resources for pod " + pod.getMetadata().getName()
					+ " [" + lastFilterSummary + "]"
					+ String.format(" (Required: CPU=%.3f, Memory=%d)", getResourceRequest(pod, "cpu"),
							(long) getResourceRequest(pod, "memory")));
		}

		// Create a task representation of the pod
		Task task = new Task(pod);
		logger.info(
				String.format("Starting TOPSIS calculation for task %s on %d nodes", task.name, eligibleNodes.size()));

		// TOPSIS criteria definitions
		// Criteria: ExecutionTime, Energy, CoreAvail, MemAvail, ResourceBalance
		int numCriteria = 5;
		// Weights for each criterion (must sum to 1.0)
		// WEIGHTS 2.1: was fixed { 0.2, 0.2, 0.2, 0.2, 0.2 }. Now the checked weights
		// read from the ConfigMap in this cycle (or the fallback).
		double[] weights = currentWeights.clone();
		// Decision matrix: rows=nodes, columns=criteria
		double[][] decisionMatrix = new double[eligibleNodes.size()][numCriteria];

		// Track estimated energy for the best node
		double[] nodeEnergyEstimates = new double[eligibleNodes.size()];

		// Step 1: Create decision matrix using eligible nodes
		Instant matrixStart = Instant.now();
		for (int i = 0; i < eligibleNodes.size(); i++) {
			try {
				NodeMetrics metrics = new NodeMetrics(eligibleNodes.get(i));

				// Calculate metrics for each node
				double executionTime = metrics.estimateExecutionTime(task);
				double energy = metrics.estimateEnergy(task);
				nodeEnergyEstimates[i] = energy; // Store the energy estimate
				double resourceBalance = Math.abs(
						metrics.availableCores / metrics.totalCores - metrics.availableMemory / metrics.totalMemory);

				// Populate decision matrix (negative for minimization criteria)
				decisionMatrix[i][0] = -executionTime; // Minimize execution time
				decisionMatrix[i][1] = -energy; // Minimize energy
				decisionMatrix[i][2] = metrics.availableCores; // Maximize core availability
				decisionMatrix[i][3] = metrics.availableMemory;// Maximize memory availability
				decisionMatrix[i][4] = -resourceBalance; // Minimize resource imbalance

				logger.info(String.format(
						"Node %s metrics - Execution Time: %.2fs, Energy: %.2fJ, "
								+ "Available Cores: %.2f, Available Memory: %.2f, Balance: %.2f",
						eligibleNodes.get(i).getMetadata().getName(), executionTime, energy, metrics.availableCores,
						metrics.availableMemory, resourceBalance));
			} catch (Exception e) {
				logger.warning(String.format("Error calculating metrics for node %s: %s",
						eligibleNodes.get(i).getMetadata().getName(), e.getMessage()));
				Arrays.fill(decisionMatrix[i], 0.0);
			}
		}

		Duration matrixTime = Duration.between(matrixStart, Instant.now());

		// Step 2: Normalize the decision matrix
		Instant normStart = Instant.now();
		double[] columnSums = new double[numCriteria];
		// Calculate Euclidean norm for each column
		for (int j = 0; j < numCriteria; j++) {
			for (int i = 0; i < eligibleNodes.size(); i++) {
				columnSums[j] += Math.pow(decisionMatrix[i][j], 2);
			}
			columnSums[j] = Math.sqrt(columnSums[j]);

			// Avoid division by zero
			if (columnSums[j] == 0) {
				columnSums[j] = 1;
				logger.warning(String.format("Column %d has sum of zero, using 1 to avoid division by zero", j));
			}
		}

		// Apply weights during normalization
		for (int i = 0; i < eligibleNodes.size(); i++) {
			for (int j = 0; j < numCriteria; j++) {
				decisionMatrix[i][j] = (decisionMatrix[i][j] / columnSums[j]) * weights[j];
			}
		}
		Duration normTime = Duration.between(normStart, Instant.now());
		// Step 3: Calculate ideal and negative-ideal solutions
		Instant idealStart = Instant.now();
		double[] idealSolution = new double[numCriteria];
		double[] negativeIdealSolution = new double[numCriteria];
		// IMPROVED 4: Double.MIN_VALUE is the smallest POSITIVE number, not the most
		// negative one. Three criteria are negative numbers, so the best value got
		// stuck near zero. Start from the most negative number instead.
		Arrays.fill(idealSolution, -Double.MAX_VALUE);
		Arrays.fill(negativeIdealSolution, Double.MAX_VALUE);

		// Find the maximum and minimum values for each criterion
		for (int j = 0; j < numCriteria; j++) {
			for (int i = 0; i < eligibleNodes.size(); i++) {
				idealSolution[j] = Math.max(idealSolution[j], decisionMatrix[i][j]);
				negativeIdealSolution[j] = Math.min(negativeIdealSolution[j], decisionMatrix[i][j]);
			}
		}
		Duration idealTime = Duration.between(idealStart, Instant.now());

		// Step 4: Calculate separations (distances) from ideal and negative-ideal
		// solutions
		Instant sepStart = Instant.now();
		double[] separationIdeal = new double[eligibleNodes.size()]; // Distance from ideal
		double[] separationNegativeIdeal = new double[eligibleNodes.size()]; // Distance from negative ideal

		// Calculate Euclidean distances
		for (int i = 0; i < eligibleNodes.size(); i++) {
			for (int j = 0; j < numCriteria; j++) {
				separationIdeal[i] += Math.pow(decisionMatrix[i][j] - idealSolution[j], 2);
				separationNegativeIdeal[i] += Math.pow(decisionMatrix[i][j] - negativeIdealSolution[j], 2);
			}
			separationIdeal[i] = Math.sqrt(separationIdeal[i]);
			separationNegativeIdeal[i] = Math.sqrt(separationNegativeIdeal[i]);
		}
		Duration sepTime = Duration.between(sepStart, Instant.now());

		// Step 5: Calculate relative closeness and select best node
		Instant selectionStart = Instant.now();
		// IMPROVED 4: closeness is between 0 and 1, so start below 0
		double maxCloseness = -1.0;
		int bestNodeIndex = 0;
		double[] closenessAll = new double[eligibleNodes.size()]; // WEIGHTS 2.1: kept for the ranking

		// Find node with highest relative closeness (closest to ideal solution)
		for (int i = 0; i < eligibleNodes.size(); i++) {
			double separationSum = separationIdeal[i] + separationNegativeIdeal[i];
			double relativeCloseness = separationSum == 0 ? 0 : separationNegativeIdeal[i] / separationSum;
			closenessAll[i] = relativeCloseness;

			logger.fine(String.format("Node %s relative closeness: %f", eligibleNodes.get(i).getMetadata().getName(),
					relativeCloseness));

			if (relativeCloseness > maxCloseness) {
				maxCloseness = relativeCloseness;
				bestNodeIndex = i;
			}
		}

		// Get final selected node and its energy estimate
		String selectedNode = eligibleNodes.get(bestNodeIndex).getMetadata().getName();
		double estimatedEnergy = nodeEnergyEstimates[bestNodeIndex];
		Duration selectionTime = Duration.between(selectionStart, Instant.now());
		Duration totalTime = Duration.between(start, Instant.now());

		// Log timing breakdown for performance analysis
		logger.info(
				String.format("TOPSIS calculation completed in %d ms with timing breakdown:", totalTime.toMillis()));
		logger.info(String.format("- Matrix creation: %d ms", matrixTime.toMillis()));
		logger.info(String.format("- Normalization: %d ms", normTime.toMillis()));
		logger.info(String.format("- Ideal solutions: %d ms", idealTime.toMillis()));
		logger.info(String.format("- Separations: %d ms", sepTime.toMillis()));
		logger.info(String.format("- Final selection: %d ms", selectionTime.toMillis()));
		logger.info(String.format("Selected node %s with relative closeness %f", selectedNode, maxCloseness));
		logger.info(String.format("Estimated energy consumption: %.4f J (%.4f kJ)", estimatedEnergy,
				estimatedEnergy / 1000.0));
		double topsisMs = msSince(topsisStartNs);

		// WEIGHTS 2.1: full ranking, best first, e.g. "1:minikube-m03=0.8010;2:minikube=0.2670"
		Integer[] order = new Integer[eligibleNodes.size()];
		for (int i = 0; i < order.length; i++) {
			order[i] = i;
		}
		Arrays.sort(order, (a, b) -> Double.compare(closenessAll[b], closenessAll[a]));
		StringBuilder ranking = new StringBuilder();
		for (int r = 0; r < order.length; r++) {
			if (r > 0) {
				ranking.append(';');
			}
			ranking.append(r + 1).append(':').append(eligibleNodes.get(order[r]).getMetadata().getName()).append('=')
					.append(String.format(Locale.ROOT, "%.4f", closenessAll[order[r]]));
		}
		logger.info(String.format(Locale.ROOT, "RANKING pod=%s weights=%s source=%s version=%s selected=%s ranking=%s",
				task.name, weightsText(weights), weightsSource, weightsVersion, selectedNode, ranking));

		return new TopsisResult(selectedNode, maxCloseness, estimatedEnergy, weights, ranking.toString(), filterMs,
				topsisMs);
	}

	/**
	 * Gets the total requested resources for a specific resource type from a pod.
	 * Sums up requests from all containers in the pod.
	 * 
	 * @param pod          The pod to check
	 * @param resourceName The resource name (e.g., "cpu", "memory")
	 * @return The total requested resource amount
	 */
	private static double getResourceRequest(V1Pod pod, String resourceName) {
		if (pod.getSpec() == null || pod.getSpec().getContainers() == null) {
			return 0.0;
		}

		// Sum resource requests from all containers
		return pod.getSpec().getContainers().stream()
				.filter(container -> container.getResources() != null && container.getResources().getRequests() != null
						&& container.getResources().getRequests().containsKey(resourceName))
				.mapToDouble(container -> {
					Quantity quantity = container.getResources().getRequests().get(resourceName);
					return parseQuantity(quantity);
				}).sum();
	}

	/**
	 * Gets all pods scheduled to a specific node.
	 * 
	 * @param nodeName The name of the node
	 * @return List of pods on the node
	 * @throws ApiException If there's an error calling the Kubernetes API
	 */
	private static List<V1Pod> getPodsByNodeName(String nodeName) throws ApiException {
		// IMPROVED 2: use the pods read once at the start of this cycle
		if (activePodsByNode != null) {
			return activePodsByNode.getOrDefault(nodeName, Collections.emptyList());
		}
		String fieldSelector = String.format("spec.nodeName=%s", nodeName);
		V1PodList podList = api.listPodForAllNamespaces(null, null, fieldSelector, null, null, null, null, null, null,
				null);
		return podList.getItems();
	}

	/**
	 * Binds a pod to a node by creating a binding object and posting it to the
	 * Kubernetes API. Also creates an event to record the scheduling decision.
	 * 
	 * @param api      Kubernetes API client
	 * @param pod      The pod to bind
	 * @param nodeName The name of the node to bind to
	 * @throws ApiException If there's an error calling the Kubernetes API
	 */
	private static double[] bindPodToNode(CoreV1Api api, V1Pod pod, String nodeName) throws ApiException {
		Instant bindStart = Instant.now();
		logger.info(String.format("Starting pod binding process at %s", bindStart));

		try {
			// Create binding object
			V1Binding binding = new V1Binding().metadata(new V1ObjectMeta().name(pod.getMetadata().getName()))
					.target(new V1ObjectReference().apiVersion("v1").kind("Node").name(nodeName));

			// API call to create the pod binding
			// WEIGHTS 2.1: bind is timed alone (until Kubernetes accepts it), the event separately
			long bindStartNs = System.nanoTime();
			api.createNamespacedPodBinding(pod.getMetadata().getName(), pod.getMetadata().getNamespace(), binding, null,
					null, null, null);
			double bindMs = msSince(bindStartNs);
			long eventStartNs = System.nanoTime();

			// Create event with proper metadata to record the scheduling decision
			V1ObjectMeta eventMetadata = new V1ObjectMeta().name("topsis-scheduled-" + pod.getMetadata().getName() + "-"
					+ UUID.randomUUID().toString().substring(0, 8)).namespace(pod.getMetadata().getNamespace());

			CoreV1Event event = new CoreV1Event().metadata(eventMetadata).type("Normal").reason("Scheduled")
					.message("Pod scheduled by topsis-scheduler")
					.involvedObject(new V1ObjectReference().kind("Pod").name(pod.getMetadata().getName())
							.namespace(pod.getMetadata().getNamespace()).uid(pod.getMetadata().getUid()))
					.source(new V1EventSource().component("topsis-scheduler"));

			double eventMs = 0.0;
			try {
				api.createNamespacedEvent(pod.getMetadata().getNamespace(), event, null, null, null, null);
				eventMs = msSince(eventStartNs);
			} catch (ApiException e) {
				// WEIGHTS 2.1: the pod is already bound; a failed event must not count as a failed placement
				eventMs = msSince(eventStartNs);
				logger.warning(String.format("Pod %s is bound but the Scheduled event failed: %s",
						pod.getMetadata().getName(), e.getMessage()));
			}

			logger.info(String.format(Locale.ROOT, "Successfully bound pod %s to node %s (bind %.3f ms, event %.3f ms)",
					pod.getMetadata().getName(), nodeName, bindMs, eventMs));
			return new double[] { bindMs, eventMs };

		} catch (ApiException e) {
			Duration errorTime = Duration.between(bindStart, Instant.now());
			logger.log(Level.SEVERE, String.format("Failed to bind pod %s to node %s after %d ms due to API error: %s",
					pod.getMetadata().getName(), nodeName, errorTime.toMillis(), e.getMessage()), e);
			logger.log(Level.SEVERE, "HTTP response body: " + e.getResponseBody());
			logger.log(Level.SEVERE, "HTTP response code: " + e.getCode());
			throw e;
		} catch (Exception e) {
			Duration errorTime = Duration.between(bindStart, Instant.now());
			logger.log(Level.SEVERE,
					String.format("Unexpected error occurred while binding pod %s to node %s after %d ms",
							pod.getMetadata().getName(), nodeName, errorTime.toMillis()),
					e);
			throw new ApiException(e);
		}
	}

	/**
	 * Represents a task to be scheduled, containing information from a Kubernetes
	 * pod. Contains methods for calculating resource requirements and computational
	 * complexity.
	 */
	private static class Task {
		private final String name; // Task name (from pod name)
		private final int linesOfCode; // Code complexity measure
		private final Map<String, Quantity> resourceRequests; // Resource requests from pod
		private final Map<String, String> annotations; // Pod annotations

		/**
		 * Creates a Task from a Kubernetes pod.
		 * 
		 * @param pod The pod to create a task from
		 */
		public Task(V1Pod pod) {
			this.name = pod.getMetadata().getName();
			this.linesOfCode = calculateLinesOfCode(pod);
			this.resourceRequests = getResourceRequests(pod);
			this.annotations = pod.getMetadata().getAnnotations() != null
					? new HashMap<>(pod.getMetadata().getAnnotations())
					: new HashMap<>();
		}

		/**
		 * Calculates lines of code from pod annotations. Can use various sources:
		 * direct code, LOC count, or GitHub repo.
		 * 
		 * @param pod The pod to analyze
		 * @return Lines of code count
		 */
		private static int calculateLinesOfCode(V1Pod pod) {
			if (pod.getMetadata() == null || pod.getMetadata().getAnnotations() == null) {
				logger.warning("No metadata or annotations found for pod " + pod.getMetadata().getName());
				return 0;
			}

			Map<String, String> annotations = pod.getMetadata().getAnnotations();

			// Try to get source code directly from annotations
			if (annotations.containsKey("task.source")) {
				String sourceCode = annotations.get("task.source");
				return countNonEmptyLines(sourceCode);
			}

			// Try to get LOC count from annotations
			if (annotations.containsKey("task.loc")) {
				try {
					return Integer.parseInt(annotations.get("task.loc"));
				} catch (NumberFormatException e) {
					logger.warning("Invalid LOC count in annotation: " + annotations.get("task.loc"));
					return 0;
				}
			}

			// Try to get from GitHub repo
			if (annotations.containsKey("task.github")) {
				String repoInfo = annotations.get("task.github");
				return getLocFromGitHub(repoInfo);
			}

			logger.warning("No LOC information found for pod " + pod.getMetadata().getName());
			return 0;
		}

		/**
		 * Counts non-empty, non-comment lines in source code.
		 * 
		 * @param sourceCode The source code as a string
		 * @return Count of significant lines
		 */
		private static int countNonEmptyLines(String sourceCode) {
			if (sourceCode == null || sourceCode.trim().isEmpty()) {
				return 0;
			}
			// Count lines that are not empty and not comments
			return (int) Arrays.stream(sourceCode.split("\n")).map(String::trim).filter(line -> !line.isEmpty())
					.filter(line -> !line.startsWith("//")).filter(line -> !line.startsWith("/*"))
					.filter(line -> !line.startsWith("*")).count();
		}

		/**
		 * Gets lines of code from a GitHub repository. Currently not implemented.
		 * 
		 * @param repoInfo GitHub repository information
		 * @return Lines of code count (currently always 0)
		 */
		private static int getLocFromGitHub(String repoInfo) {
			logger.warning("GitHub LOC calculation not implemented yet");
			return 0;
		}

		/**
		 * Gets resource requests from a pod.
		 * 
		 * @param pod The pod to analyze
		 * @return Map of resource requests
		 */
		private static Map<String, Quantity> getResourceRequests(V1Pod pod) {
			if (pod.getSpec() == null || pod.getSpec().getContainers() == null
					|| pod.getSpec().getContainers().isEmpty()
					|| pod.getSpec().getContainers().get(0).getResources() == null
					|| pod.getSpec().getContainers().get(0).getResources().getRequests() == null) {
				return new HashMap<>();
			}
			return pod.getSpec().getContainers().get(0).getResources().getRequests();
		}

		/**
		 * Gets the lines of code for this task.
		 * 
		 * @return Lines of code count
		 */
		public int getLinesOfCode() {
			return this.linesOfCode;
		}

		/**
		 * Calculates the estimated number of instructions for this task. Takes into
		 * account workload type and size from annotations.
		 * 
		 * @return Estimated instruction count
		 */
		public long calculateInstructions() {
			String workloadType = this.annotations.getOrDefault("task.type", "default");
			String workloadSize = this.annotations.getOrDefault("task.size", "small");

			int baseMultiplier = 10;

			// Adjust for workload type
			switch (workloadType.toLowerCase()) {
			case "compute_intensive":
				baseMultiplier = 15; // More instructions per line for compute-intensive tasks
				break;
			case "io_intensive":
				baseMultiplier = 8; // Fewer instructions for I/O-bound tasks
				break;
			case "memory_intensive":
				baseMultiplier = 12; // Medium instructions for memory-intensive tasks
				break;
			}

			// Apply scaling factor based on workload size
			double scalingFactor = 1.0;
			switch (workloadSize.toLowerCase()) {
			case "small":
				scalingFactor = 1.0; // Base case
				break;
			case "scalable":
				scalingFactor = 1.5; // 50% more instructions per line for scalable
				break;
			case "distributed":
				scalingFactor = 2.5; // 150% more instructions per line for distributed
				break;
			}

			return (long) (this.linesOfCode * baseMultiplier * scalingFactor);
		}
	}

	/**
	 * Represents the metrics and capabilities of a Kubernetes node. Used for
	 * estimating task execution time and energy consumption.
	 */
	private static class NodeMetrics {
		private final V1Node node; // The Kubernetes node
		private final double mips; // Million Instructions Per Second (performance)
		private final double tdp; // Thermal Design Power (watts)
		private final double availableCores; // Available CPU cores
		private final double availableMemory; // Available memory
		private final double totalCores; // Total CPU cores
		private final double totalMemory; // Total memory
		// Default instructions per line of code if not specified
		private static final double INSTRUCTIONS_PER_LOC = Double
				.parseDouble(System.getProperty("INSTRUCTIONS_PER_LOC", "10"));
		// Ratio of power consumption at idle vs. full load
		private static final double IDLE_POWER_RATIO = 0.3;

		/**
		 * Creates NodeMetrics for a Kubernetes node. Calculates performance metrics and
		 * available resources.
		 * 
		 * @param node The Kubernetes node
		 * @throws ApiException If there's an error calling the Kubernetes API
		 */
		public NodeMetrics(V1Node node) throws ApiException {
			this.node = node;
			Map<String, String> labels = node.getMetadata().getLabels();
			Map<String, Quantity> allocatable = node.getStatus().getAllocatable();

			// Get total resources
			this.totalCores = allocatable.containsKey("cpu") ? parseQuantity(allocatable.get("cpu")) : 1.0;
			this.totalMemory = allocatable.containsKey("memory") ? parseQuantity(allocatable.get("memory")) : 1024.0;

			// Calculate used resources
			List<V1Pod> nodePods = getPodsByNodeName(node.getMetadata().getName());
			double usedCpu = nodePods.stream().mapToDouble(pod -> getResourceRequest(pod, "cpu")).sum();
			double usedMemory = nodePods.stream().mapToDouble(pod -> getResourceRequest(pod, "memory")).sum();

			// Calculate available resources
			this.availableCores = Math.max(0.0, this.totalCores - usedCpu);
			this.availableMemory = Math.max(0.0, this.totalMemory - usedMemory);

			// Calculate performance metrics based on CPU features
			double efficiency = calculateEfficiencyMultiplier(labels);
			this.mips = this.totalCores * 2000 * efficiency; // 2000 MIPS per core baseline
			this.tdp = this.totalCores * 25 * efficiency; // 25 watts per core baseline
		}

		/**
		 * Calculates an efficiency multiplier based on CPU features in node labels.
		 * Rewards nodes with advanced features like hyper-threading, AVX instructions,
		 * etc.
		 * 
		 * @param labels Node labels containing CPU feature information
		 * @return Efficiency multiplier (1.0 = baseline)
		 */
		private double calculateEfficiencyMultiplier(Map<String, String> labels) {
			if (labels == null) {
				return 1.0;
			}

			double multiplier = 1.0;

			// Apply bonuses for CPU features
			if (labels.containsKey("feature.node.kubernetes.io/cpu-hardware_multithreading"))
				multiplier *= 1.2; // 20% bonus for hyper-threading
			if (labels.containsKey("feature.node.kubernetes.io/cpu-cpuid.AVX"))
				multiplier *= 1.1; // 10% bonus for AVX
			if (labels.containsKey("feature.node.kubernetes.io/cpu-cpuid.AVX2"))
				multiplier *= 1.15; // 15% bonus for AVX2
			if (labels.containsKey("feature.node.kubernetes.io/cpu-cpuid.FMA3"))
				multiplier *= 1.1; // 10% bonus for FMA3

			return multiplier;
		}

		/**
		 * Estimates execution time for a task on this node. Based on task complexity
		 * and node performance.
		 * 
		 * @param task The task to execute
		 * @return Estimated execution time in seconds
		 */
		public double estimateExecutionTime(Task task) {
			if (task == null || task.getLinesOfCode() == 0) {
				return 0.0;
			}

			// Calculate total instructions based on task complexity
			double totalInstructions = task.calculateInstructions();
			// Determine how much of the node's compute power will be used
			Quantity cpuRequest = task.resourceRequests.get("cpu");
			double requestedCores = cpuRequest != null ? parseQuantity(cpuRequest) : 1.0;
			double coreRatio = Math.min(requestedCores / totalCores, 1.0);
			// Calculate effective MIPS (accounting for partial core usage)
			double effectiveMips = mips * coreRatio;

			// Time = Instructions / MIPS (but avoid division by zero)
			return effectiveMips > 0 ? totalInstructions / effectiveMips : Double.MAX_VALUE;
		}

		/**
		 * Estimates energy consumption for executing a task on this node. Based on
		 * execution time, TDP, and core utilization.
		 * 
		 * @param task The task to execute
		 * @return Estimated energy consumption in Joules
		 */
		public double estimateEnergy(Task task) {
			if (task == null)
				return 0.0;

			// Calculate execution time and core utilization
			double executionTime = estimateExecutionTime(task);
			Quantity cpuRequest = task.resourceRequests.get("cpu");
			double requestedCores = cpuRequest != null ? parseQuantity(cpuRequest) : 1.0;

			// Calculate energy consumption
			double coreRatio = requestedCores / totalCores;
			// Energy for active cores
			double activeEnergy = tdp * coreRatio * executionTime;
			// Energy for idle cores (uses less power)
			double idleEnergy = tdp * IDLE_POWER_RATIO * (1 - coreRatio) * executionTime;

			return activeEnergy + idleEnergy;
		}
	}
}