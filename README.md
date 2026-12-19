# AIRPORT INTELLIGENCE
### BIM-Based Spatial and Operational Performance Evaluation
Version 0.9.7

## 1. About the Application

Airport Intelligence is a research-based application designed to evaluate the spatial and operational performance of airport terminals before construction or operation.

The application transforms Building Information Models (BIM) into intelligent spatial networks, allowing architects, designers, and airport planners to investigate passenger movement, accessibility, spatial connectivity, visibility, congestion, processing facilities, and operational efficiency.

Users can evaluate existing terminal designs, simulate different operational scenarios, identify critical spaces, and compare alternative architectural configurations.

## 2. Installation and Setup

### Requirements

- Visual Studio Code
- Python 3.11 or 3.12 (recommended)
- A web browser, preferably Google Chrome or Microsoft Edge
- An airport terminal model in IFC format

### Step 1 — Open the Project

1. Extract the application ZIP file.
2. Open Visual Studio Code.
3. Select File > Open Folder.
4. Select the extracted Airport Intelligence folder.
5. Open the terminal through Terminal > New Terminal.

### Step 2 — Install Dependencies

Run the following command in the terminal:

```bash
python -m pip install -r requirements.txt
```

Wait until all required Python libraries have been installed.

### Step 3 — Launch the Application

Run:

```bash
python run_app.py
```

Open the following address in your web browser:

http://127.0.0.1:8765

Keep the VS Code terminal running while using the application.

## 3. Preparing the BIM Model

Before importing an airport model, ensure that:

- The model is exported in IFC format.
- Functional spaces are defined using rooms or IfcSpace elements.
- Spaces have clear and identifiable names.
- Entrances, departure gates, circulation areas, and processing facilities are correctly represented.
- Walls, doors, and openings are accurately modeled.
- Restricted areas and passenger-accessible spaces are distinguishable.

The accuracy of the analysis depends on the quality and completeness of the imported IFC model.

Sample IFC models are available in the `data/inputs/` folder.

## 4. Importing an Airport Model

1. Navigate to the Projects page or select IMPORT.
2. Select an IFC file from your computer.
3. Click ANALYZE.
4. Wait for the application to process the model.
5. Select the analyzed airport from the Design Option dropdown.

The application automatically extracts spatial information, identifies functional relationships, generates the spatial network, and calculates the available analyses.

The initial analysis may take several minutes, depending on the size and complexity of the model.

## 5. Application Navigation

### 5.1 Overview

The Overview page introduces the research framework and provides a summary of the airport's evaluated performance.

Users can explore the analytical methodology, performance benchmarks, research references, and available spatial intelligence tools.

### 5.2 Spatial Intelligence

Use the Graph Analysis dropdown to explore the following analyses:

- **Connectivity:** Identifies connections and functional relationships between airport spaces.
- **Reachability:** Evaluates which passenger spaces are accessible from public entrances.
- **Betweenness Centrality:** Identifies critical circulation areas based on their importance within the spatial network.
- **Checkpoint Sequence:** Displays the mandatory processing stages of a selected passenger journey.
- **Shortest Path:** Identifies the shortest valid walking route between an entrance and a departure gate through the required checkpoints.
- **Visibility Analysis:** Evaluates visual connectivity through Visibility Graph Analysis (VGA) and point-based isovist analysis.

Depending on the selected analysis, users can switch between 2D and 3D views, explore the graph alongside the architectural plan, and display labels, connections, and distances.

### 5.3 Passenger Journeys

The Passenger Journeys page allows users to configure operational parameters and investigate individual passenger journeys.

#### Configure Operational Parameters

Adjust the following inputs according to the airport's operational requirements:

- Terminal type: Domestic, International, or Mixed.
- Peak-hour passenger demand.
- Passenger distribution across entrances.
- Passenger distribution across departure gates.
- Flight schedules and expected passenger quantities.
- Number of operating processing facilities.
- Travelator locations and lengths.

For flight-based analysis, enter the flight details, departure time, assigned gate, expected passengers, and flight type where applicable. Select Use Flight Schedule to activate this demand mode.

Processing facility recommendations can be used as a starting point when actual operating quantities are unavailable.

The application recalculates operational results when relevant parameters are modified.

#### Evaluate a Passenger Journey

1. Select an airport entrance.
2. Select a departure gate.
3. Select the passenger type, where applicable.
4. Select the desired hour of the day.
5. Review the highlighted passenger route and journey results.

A typical international departure journey follows this sequence:

Entrance → Initial Screening → Check-in → Security Screening → Passport Control → Departure Gate

The required sequence varies according to the terminal configuration and passenger type.

The application evaluates:

- Total travel distance.
- Walking and assisted movement time.
- Processing time.
- Queue waiting time.
- Circulation-related delays.
- Total passenger journey time.
- Journey efficiency.

The Journey Time Comparison matrix allows users to compare evaluated entrance-to-gate journeys at the selected hour.

#### Adding a Travelator

1. Select the passenger journey and intended direction of movement.
2. Expand the Travelators configuration section.
3. Select "+ Pin travelator on plan".
4. Click the intended travelator center on the floor plan.
5. Enter the travelator length in meters.
6. Review the placement status and updated journey results.

The travelator must fit within valid circulation geometry. Its assistance applies only to routes overlapping the belt in the appropriate direction.

Travelator movement savings and total journey time are evaluated separately.

### 5.4 Performance

The Performance page provides an integrated assessment of airport-wide operational performance.

Use the time-of-day control to investigate how performance changes throughout the design day.

The page includes:

- Overall airport performance score.
- Journey Efficiency score.
- Spatial Comfort score.
- Passenger demand by hour.
- Average passenger journey time.
- Average travel distance.
- Average queue waiting time.
- Congestion visualization.
- Spatial comfort assessment.
- Critical processing facilities.
- Number of evaluated routes and gates exceeding the journey time reference.

Users can identify critical operating hours and investigate how changes in demand, equipment quantities, or travelators influence airport performance.

### 5.5 Compare

The Compare page allows users to evaluate different airport models or architectural design alternatives.

1. Import at least two IFC models.
2. Select the primary design option.
3. Navigate to Compare.
4. Select the second airport or design option.
5. Review their performance results at the selected hour.

For a meaningful architectural comparison, use equivalent operational assumptions wherever possible.

### 5.6 Projects

The Projects page allows users to import, analyze, and access previously analyzed airport models and design alternatives.

Operational configurations are saved automatically for each airport.

### 5.7 Airport Intelligence Copilot

Select ASK COPILOT to ask questions about the currently selected airport and its available analytical results.

Example questions:

- What is the overall airport performance?
- What is the longest passenger journey?
- What is the average travel distance?
- Which spaces experience the greatest delays?
- How efficient is the selected passenger journey?

The Copilot provides responses based on the available application data and supported questions.

## 6. Research Parameters and Benchmarks

The application uses the following research-based assumptions:

| Parameter | Reference |
|---|---|
| Base walking speed | 1.1 m/s |
| Additional travelator speed | 0.5 m/s |
| Passenger journey time reference | 45 minutes |
| Journey Efficiency weighting | 60% |
| Spatial Comfort weighting | 40% |
| Default analytical grid resolution | 1.5 m |
| Adaptive grid resolution | 2.75 m, where required |
| Spatial Level of Service target | Optimum |
| Default peak-hour passenger demand | 600 passengers/hour |

The overall performance assessment combines Journey Efficiency and Spatial Comfort.

Travel distance is reported as a descriptive indicator rather than being assessed against a fixed distance threshold.

Further information about the research methodology, assumptions, and references is available on the Overview page.

## 7. Exporting Results

Select EXPORT in the top navigation bar to download the current candidate analysis data in JSON format for further investigation or documentation.

## 8. Recommended Workflow

1. Prepare the architectural BIM model.
2. Export the model in IFC format.
3. Import and analyze the IFC model.
4. Review spatial connectivity and reachability.
5. Configure operational parameters.
6. Investigate individual passenger journeys.
7. Evaluate overall airport performance.
8. Identify spatial and operational weaknesses.
9. Test alternative operational scenarios or architectural designs.
10. Compare results and refine the proposed design.

## 9. Limitations

Airport Intelligence is a research prototype intended to support architectural decision-making during the airport design process.

Results depend on IFC model quality, space classification, geometry completeness, operational inputs, and research assumptions.

Incomplete or unverified routes are identified as unavailable rather than treated as having zero travel time. Results based on estimated equipment quantities or simplified geometry should be interpreted as provisional.

Visibility and congestion analyses are model-based estimates and should not be interpreted as direct measurements of passenger behavior.

The application does not replace detailed airport operational simulation, professional engineering assessments, or regulatory compliance verification.

When upgrading from an earlier version, reimport IFC models to regenerate the pedestrian geometry and updated spatial analyses.

## 10. Author

Ahmad Al Baltaji 