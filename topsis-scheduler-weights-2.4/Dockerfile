# Builds the TOPSIS scheduler from the GreenCube source code.
# Stage 1 compiles it with Maven, stage 2 runs it with a small Java runtime.
FROM maven:3.9-eclipse-temurin-17 AS build
WORKDIR /build
COPY pom.xml .
COPY src ./src
RUN mvn -B -q clean package

FROM eclipse-temurin:17-jre
WORKDIR /app
COPY --from=build /build/target/topsis-scheduler-1.0-SNAPSHOT.jar /app/scheduler.jar
CMD ["java", "-jar", "scheduler.jar"]
